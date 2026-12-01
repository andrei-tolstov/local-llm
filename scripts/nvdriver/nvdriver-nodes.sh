#!/bin/bash
# Идемпотентная подготовка узлов /dev/nvidia*, /dev/char/195:*, staged /sys/module,
# маскировки nvidia-modprobe и динамической CDI-спецификации /var/run/cdi/nvidia.yaml
# для работы немодифицированных CUDA/NVML/Docker-клиентов поверх nvidia_rs.ko.
set -euo pipefail

TARGET_BDF="${NVDRIVER_TARGET_BDF:-0000:04:00.0}"
MASK_FILE="/etc/nvdriver/nvidia-modprobe.mask"
STAGE_ROOT="/run/nvdriver-stage"
STAGE_SYSFS="${STAGE_ROOT}/sysfs"
STAGE_MOD="${STAGE_ROOT}/sysmodule"
CDI_OUT="/var/run/cdi/nvidia.yaml"

# 1. Гарантируем, что nvidia_rs загружен и держит целевой GPU.
if [ ! -d /sys/module/nvidia_rs ]; then
    modprobe nvidia_rs
fi

drv=$(readlink -f "/sys/bus/pci/devices/${TARGET_BDF}/driver" 2>/dev/null || true)
if [ "${drv##*/}" != "nvidia_rs" ]; then
    echo "ERROR: ${TARGET_BDF} is bound to '${drv##*/}' instead of nvidia_rs" >&2
    exit 1
fi

# 2. Ждём появления misc-устройств, которые создаёт nvidia_rs.ko.
for _ in $(seq 1 100); do
    if [ -c /dev/nvidia-rs-rmapi-ctl ] && [ -c /dev/nvidia-rs-uvm ] && [ -c /dev/nvidia-rs-rmapi-gpu0 ]; then
        break
    fi
    sleep 0.1
done
for dev in /dev/nvidia-rs-rmapi-ctl /dev/nvidia-rs-uvm /dev/nvidia-rs-rmapi-gpu0; do
    [ -c "$dev" ] || { echo "ERROR: missing character device $dev" >&2; exit 1; }
    chmod 0666 "$dev"
done

# 3. Привязываем стандартные пути /dev/nvidia* к misc-узлам nvidia_rs и обновляем /dev/char/195:*.
bind_dev() {
    local src="$1"
    local dst="$2"
    local src_dev dst_dev
    src_dev=$(stat -Lc '%t:%T' "$src")
    if mountpoint -q "$dst" 2>/dev/null; then
        dst_dev=$(stat -Lc '%t:%T' "$dst" 2>/dev/null || true)
        [ "$dst_dev" = "$src_dev" ] && return 0
        umount "$dst"
    fi
    [ -e "$dst" ] || touch "$dst"
    mount --bind "$src" "$dst"
}

bind_dev /dev/nvidia-rs-rmapi-ctl /dev/nvidiactl
bind_dev /dev/nvidia-rs-uvm /dev/nvidia-uvm
for src in /dev/nvidia-rs-rmapi-gpu[0-9]*; do
    [ -c "$src" ] || continue
    idx="${src#/dev/nvidia-rs-rmapi-gpu}"
    bind_dev "$src" "/dev/nvidia${idx}"
done

mkdir -p /dev/char
ln -sfn ../nvidiactl /dev/char/195:255
for src in /dev/nvidia-rs-rmapi-gpu[0-9]*; do
    [ -c "$src" ] || continue
    idx="${src#/dev/nvidia-rs-rmapi-gpu}"
    ln -sfn "../nvidia${idx}" "/dev/char/195:${idx}"
done

# 4. Staged /sys/module: libcuda/NVML проверяют /sys/module/{nvidia,nvidia_uvm}/initstate.
mkdir -p "$STAGE_SYSFS"
mountpoint -q "$STAGE_SYSFS" || mount -t sysfs sysfs "$STAGE_SYSFS"
orig="${STAGE_SYSFS}/module"

if [ ! -e /sys/module/.nvdriver-cover ]; then
    if [ -d "$STAGE_MOD" ]; then
        for m in "$STAGE_MOD"/*; do
            [ -e "$m" ] || continue
            umount -R "$m" 2>/dev/null || true
        done
        rm -rf "$STAGE_MOD"
    fi
    mkdir -p "$STAGE_MOD"
    touch "${STAGE_MOD}/.nvdriver-cover"
    for e in "$orig"/*; do
        b=$(basename "$e")
        case "$b" in nvidia|nvidia_uvm) continue;; esac
        if [ -d "$e" ]; then
            mkdir -p "${STAGE_MOD}/${b}"
            mount --rbind "$e" "${STAGE_MOD}/${b}" || true
        elif [ -f "$e" ]; then
            touch "${STAGE_MOD}/${b}"
            mount --bind "$e" "${STAGE_MOD}/${b}" || true
        fi
    done
    for m in nvidia nvidia_uvm; do
        mkdir -p "${STAGE_MOD}/${m}"
        printf 'live\n' > "${STAGE_MOD}/${m}/initstate"
        chmod 0444 "${STAGE_MOD}/${m}/initstate"
    done
    mount --rbind "$STAGE_MOD" /sys/module
fi

# 5. Маскируем /usr/bin/nvidia-modprobe, чтобы NVML/libcuda не пытались грузить stock nvidia.ko.
if [ -e /usr/bin/nvidia-modprobe ] && [ -f "$MASK_FILE" ]; then
    mountpoint -q /usr/bin/nvidia-modprobe || mount --bind "$MASK_FILE" /usr/bin/nvidia-modprobe
fi

# 6. Динамически генерируем CDI-спецификацию (minor-номера misc-устройств меняются при каждой загрузке).
mkdir -p /var/run/cdi
nvidia-ctk cdi generate --output="$CDI_OUT" >/dev/null
python3 - "$CDI_OUT" <<'PYEOF'
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert "containerEdits:" in s, "Missing containerEdits in CDI spec"

if "/sys/module" not in s:
    sys_mount = (
        "        - hostPath: /run/nvdriver-stage/sysmodule\n"
        "          containerPath: /sys/module\n"
        "          options:\n"
        "            - ro\n"
        "            - rbind\n"
        "            - rprivate\n"
    )
    if "\n    mounts:\n" in s:
        s = s.replace("\n    mounts:\n", "\n    mounts:\n" + sys_mount, 1)
    else:
        s += "\n    mounts:\n" + sys_mount

if "../nvidia0::/dev/char/195:0" not in s:
    target = "            - create-symlinks\n"
    assert target in s, "Missing create-symlinks hook in CDI spec"
    s = s.replace(
        target,
        "            - create-symlinks\n"
        "            - --link\n"
        "            - ../nvidia0::/dev/char/195:0\n"
        "            - --link\n"
        "            - ../nvidiactl::/dev/char/195:255\n",
        1,
    )

p.write_text(s)
PYEOF
