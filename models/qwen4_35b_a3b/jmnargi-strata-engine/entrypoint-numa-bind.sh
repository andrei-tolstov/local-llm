#!/bin/sh
# Привязка памяти процесса (и всех дочерних процессов: server.py, strata, strata-vision)
# к указанному NUMA-узлу через Linux SYS_set_mempolicy:
#   NUMA_POLICY=bind      (по умолчанию, MPOL_BIND=2)      — строго только этот узел (для isolate)
#   NUMA_POLICY=preferred (MPOL_PREFERRED=1)               — первично этот узел, разрешая Strata mbind() на другие узлы (для mirror)
# Требует cap_add: [SYS_NICE] в docker-compose.
set -u

NODE="${NUMA_NODE:-0}"
POLICY="${NUMA_POLICY:-bind}"

exec /opt/strata/.venv/bin/python - "$NODE" "$POLICY" "$@" <<'PYEOF'
import ctypes, os, sys

node = int(sys.argv[1])
policy_name = sys.argv[2].strip().lower()
args = sys.argv[3:]

# Linux MPOL_PREFERRED = 1, MPOL_BIND = 2
mpol = 1 if policy_name == "preferred" else 2
libc = ctypes.CDLL("libc.so.6", use_errno=True)
SYS_set_mempolicy = 238  # x86_64 Linux
nodemask = ctypes.c_ulong(1 << node)
rc = libc.syscall(SYS_set_mempolicy, mpol, ctypes.byref(nodemask), ctypes.c_ulong(64))
if rc != 0:
    err = ctypes.get_errno()
    sys.stderr.write(f"[numa-bind] WARNING: set_mempolicy({policy_name}, node={node}) failed: errno={err}\n")
else:
    sys.stderr.write(f"[numa-bind] {policy_name} -> NUMA node {node} active\n")
sys.stderr.flush()

os.execv("./docker-entrypoint.sh", ["./docker-entrypoint.sh"] + args)
PYEOF
