# Внедрение `QuixiAI/nvdriver` (`nvidia_rs.ko`) на `192.168.50.38` для `Strata-V100` (`Qwen3.8-Flash-Next`)

Дата: 2026-12-01  
Хост: `192.168.50.38` (Debian 13 Trixie, ядро `6.12.107+deb13-amd64`, `Intel Xeon E5-2696 v2` без AVX2, `125 GiB` RAM, `Tesla V100-PCIE-32GB` `sm_70` `0000:04:00.0`).

---

## 1. Архитектурное решение: `nvdriver` + `CUDA 12.8` native

- **`QuixiAI/nvdriver` (`nvidia_rs.ko`)** — это открытый `#![no_std]` Rust-драйвер **уровня ядра Linux** (замена `nvidia.ko`), работающий с немодифицированным userspace `580.178.04` (`libcuda.so`, `libnvidia-ml.so`, `nvidia-smi`).
- Движок **`Strata-V100`** (`strata-v100:cuda12.8-sm70-avx-vcpu`) по-прежнему собирается и запускается на нативном **CUDA Toolkit 12.8 (`sm_70`, `-DSTRATA_ISA_FLOOR=avx`)**:
  - На `Xeon E5-2696 v2` без AVX2 релизные образы на CUDA 13 падают с `SIGILL (exit 132)`.
  - Прослойка `volta-forever` (трансляция CUDA 13 → `sm_70`) не используется и не требуется: нативные Volta-пути `Strata-V100` на CUDA 12.8 работают без оверхеда JIT-трансляции.
- Драйвер хоста обновлён с Debian-пакетов `550.163.01` на официальный userspace `580.178.04` (с которого также извлечена обязательная для GV100 bring-up прошивка `/lib/firmware/nvidia-rs/580.178.04/gv100.fw`).

---

## 2. Результаты A/B-тестирования (`Qwen3.8-Flash-Next` `IQ3_S`, контекст `200 000`)

Условия: контейнер `flash-next-strata-llama-server` (`strata-v100:cuda12.8-sm70-avx-vcpu`), `KV=int8`, `--ple-io ram`, VRAM кэш экспертов ~`24.4–24.5 GiB` (`12 855–12 901` экспертов), фиксированный промпт ~`6 350` токенов.

| Конфигурация | Частоты SM / HBM2 | Prefill (~6350 tok) | Decode (fresh ~512 tok) | Decode (cached 256 tok) | Expert cache hit | Max GPU / HBM2 | Max Power | Xid / ECC |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **Baseline** (`550.163.01`) | `1380 / 877 MHz` | `1784.4 – 1814.2 tok/s` | `86.4 tok/s` (холодн. `76.8`) | `83.9 tok/s` | `98.0–99.1%` | `48 °C / 46 °C` | `211.5 W` | `0` |
| **`nvdriver` Прогон A** (`v100_hbm_ndiv=0`) | `1290 / 877 MHz` | `1687.2 – 1710.9 tok/s` | `83.8 tok/s` (холодн. `77.4`) | `84.9 tok/s` | `98.0–99.0%` | `46 °C / 46 °C` | `225.5 W` | `0` |
| **`nvdriver` Прогон B** (`v100_hbm_ndiv=82`) | `1290 / 1107 MHz` | `1772.6 – 1833.4 tok/s` | **`90.8 – 93.0 tok/s`** | **`91.0 – 91.1 tok/s`** | `98.6–99.7%` | `48 °C / 48 °C` | `228.5 W` | `0` |

### Выводы по замерам
1. **Разгон HBM2 (`877.5 → 1107.0 MHz`, `v100_hbm_ndiv=82`, спецификация V100S)**:
   - Ускорил генерацию (decode) на **+8.4–11.0%** относительно `877 MHz` на `nvdriver` и на **+5.1–8.6%** относительно проприетарного `550.163.01`.
   - Полностью компенсировал ограничение частоты ядра SM (`1380 → 1290 MHz`, связанное с отсутствием PMU VOLT HS scaling в `nvdriver`) на фазе prefill (`1772.6 – 1833.4 tok/s` против `1784.4 – 1814.2 tok/s`).
2. **Тепловой режим и питание**:
   - `v100-fancontrol.service` корректно читает обе температуры (`temperature.gpu` и `temperature.memory`).
   - Пиковая температура GPU/HBM2 под нагрузкой осталась на уровне `48 °C`, энергопотребление — `228.5 W` (в пределах `250 W` TDP V100 PCIe).

---

## 3. Конфигурация постоянного закрепления на `192.168.50.38`

| Компонент | Путь на хосте | Назначение |
|---|---|---|
| Исходники / сборка `nvdriver` | `/opt/nvdriver`, `/usr/src/nvdriver-0.2.0` | `QuixiAI/nvdriver` `v0.2.0` (`37d716a`, `rustc 1.100.0`, target `x86_64-unknown-none`, DKMS `nvdriver/0.2.0`); поддерживает `nvidia-smi -pl 250` |
| Модуль ядра | `/lib/modules/6.12.107+deb13-amd64/updates/nvdriver/nvidia_rs.ko` | Основной драйвер GPU (встроенный UVM) |
| Прошивка GV100 | `/lib/firmware/nvidia-rs/580.178.04/gv100.fw` | Обязательный контейнер микрокода (извлечён из `nv-kernel.o_binary` `580.178.04`) |
| Настройки `modprobe` | `/etc/modprobe.d/nvdriver.conf` ([nvdriver.conf](file:///c:/Users/andrei/projects/local-llm/scripts/nvdriver/nvdriver.conf)) | `pci_target=0000:04:00.0 runtime_engines=1 live_pci_irq=1 driver_version=580.178.04 v100_hbm_ndiv=82`; blacklist и stub для стоковых `nvidia*`; modalias `0x10de:0x1db6` → `nvidia_rs` |
| Автозагрузка при старте | `/etc/modules-load.d/nvdriver.conf` | `nvidia_rs` (плюс обновление `initramfs`) |
| Инициализация узлов и CDI | `/usr/local/sbin/nvdriver-nodes.sh` ([nvdriver-nodes.sh](file:///c:/Users/andrei/projects/local-llm/scripts/nvdriver/nvdriver-nodes.sh)) | Привязка `/dev/nvidiactl`, `/dev/nvidia0`, `/dev/nvidia-uvm`, `/dev/char/195:*`; staged `/sys/module/{nvidia,nvidia_uvm}/initstate`; маска `/usr/bin/nvidia-modprobe` (`/etc/nvdriver/nvidia-modprobe.mask`); генерация `/var/run/cdi/nvidia.yaml` |
| Systemd-сервис | `/etc/systemd/system/nvdriver-nodes.service` ([nvdriver-nodes.service](file:///c:/Users/andrei/projects/local-llm/scripts/nvdriver/nvdriver-nodes.service)) | Стартует после `systemd-modules-load.service` и до `docker.service`, `containerd.service`, `v100-fancontrol.service` |
| Маскировка штатного CDI-refresh | `nvidia-cdi-refresh.{service,path}` → `/dev/null` | Замаскированы (`systemctl mask`), чтобы триггер `nvidia-container-toolkit` не перезаписывал `/var/run/cdi/nvidia.yaml` при старте без патчей `/sys/module` и `/dev/char/195:*` |
| Docker GPU runtime | `/etc/nvidia-container-runtime/config.toml` | `mode = "cdi"`, `load-kmods = false` (бэкап оригинала: `config.toml.bak`) |

### Почему для Docker используется режим CDI

В отличие от проприетарного `nvidia.ko` (`char` major `195` и `235`), `nvidia_rs.ko` регистрирует `misc`-устройства (`major 10`, динамические `minor`). В legacy-режиме `nvidia-container-cli` создаёт внутри контейнера `mknod` с жёстко зашитыми `195:0` / `195:255`, которые не связаны с `nvidia_rs.ko`.

В режиме **CDI** (`/var/run/cdi/nvidia.yaml` генерируется динамически на каждом старте `nvdriver-nodes.service` через `nvidia-ctk cdi generate`):
- Пробрасываются актуальные host-узлы `major: 10`;
- В `containerEdits.mounts` монтируется `/run/nvdriver-stage/sysmodule` → `/sys/module` (`ro,rbind,rprivate`) для проверки `initstate`;
- В `create-symlinks` hook добавляются `--link ../nvidia0::/dev/char/195:0` и `--link ../nvidiactl::/dev/char/195:255`.

Оба профиля `Strata-V100` (`flash-next-strata-llama-server` для `IQ3_S` и `flash-next-ud-q4-strata-llama-server` для `UD-Q4_K_XL` в [docker-compose.strata-ud-q4.yml](file:///c:/Users/andrei/projects/local-llm/models/qwen3.8_flash_next/jmnargi-strata-engine/docker-compose.strata-ud-q4.yml)) пересозданы под работу через CDI.

---

## 4. Процедура отката на штатный проприетарный `580.178.04`

Если потребуется вернуться на проприетарный модуль `nvidia.ko` (`580.178.04`):

```bash
# 1. Остановить GPU-контейнеры и сервис охлаждения
docker stop flash-next-strata-llama-server flash-next-ud-q4-strata-llama-server 2>/dev/null || true
systemctl stop v100-fancontrol.service

# 2. Отключить автозагрузку nvdriver и вернуть config.toml + штатный CDI-refresh
systemctl disable --now nvdriver-nodes.service
systemctl unmask nvidia-cdi-refresh.path nvidia-cdi-refresh.service
systemctl enable --now nvidia-cdi-refresh.path
rm -f /etc/modprobe.d/nvdriver.conf /etc/modules-load.d/nvdriver.conf
cp /etc/nvidia-container-runtime/config.toml.bak /etc/nvidia-container-runtime/config.toml
update-initramfs -u -k "$(uname -r)"

# 3. Размонтировать staged /sys/module, маску modprobe и узлы /dev/nvidia*
umount /usr/bin/nvidia-modprobe 2>/dev/null || true
umount -R /sys/module 2>/dev/null || true
umount /run/nvdriver-stage/sysfs 2>/dev/null || true
bash /opt/nvdriver/tools/bind_dev_nodes.sh --unbind || true
rm -f /var/run/cdi/nvidia.yaml /dev/char/195:*

# 4. Выгрузить nvidia_rs и загрузить штатный nvidia
rmmod nvidia_rs
modprobe nvidia nvidia_uvm nvidia_modeset nvidia_drm
systemctl start v100-fancontrol.service

# 5. Пересоздать оба контейнера Strata обратно под legacy runtime
cd /opt/local-llm/models/qwen3.8_flash_next/jmnargi-strata-engine
docker compose --env-file .env -f docker-compose.strata-v100.yml up -d --force-recreate
docker compose -p flash-next-ud-q4 --env-file .env.ud-q4 -f docker-compose.strata-ud-q4.yml up --no-start --force-recreate
```
