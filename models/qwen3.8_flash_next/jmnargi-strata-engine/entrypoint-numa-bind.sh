#!/bin/sh
# Строгая привязка памяти процесса (и всех дочерних процессов: server.py, strata, strata-vision)
# к указанному NUMA-узлу через Linux SYS_set_mempolicy(MPOL_BIND).
# Требует cap_add: [SYS_NICE] в docker-compose.
set -u

NODE="${NUMA_NODE:-0}"

exec /opt/strata/.venv/bin/python - "$NODE" "$@" <<'PYEOF'
import ctypes, os, sys

node = int(sys.argv[1])
args = sys.argv[2:]

libc = ctypes.CDLL("libc.so.6", use_errno=True)
SYS_set_mempolicy = 238  # x86_64 Linux
MPOL_BIND = 2
nodemask = ctypes.c_ulong(1 << node)
rc = libc.syscall(SYS_set_mempolicy, MPOL_BIND, ctypes.byref(nodemask), ctypes.c_ulong(64))
if rc != 0:
    err = ctypes.get_errno()
    sys.stderr.write(f"[numa-bind] WARNING: set_mempolicy(MPOL_BIND, node={node}) failed: errno={err}\n")
else:
    sys.stderr.write(f"[numa-bind] MPOL_BIND -> NUMA node {node} active\n")
sys.stderr.flush()

os.execv("./docker-entrypoint.sh", ["./docker-entrypoint.sh"] + args)
PYEOF
