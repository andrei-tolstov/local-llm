#!/usr/bin/env python3
"""
Lightweight 24/7 hardware & overclocking error monitor for Linux servers.
Logs structured events to /var/log/hw-error-monitor/events.jsonl and summary.log.
"""
import argparse
import glob
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections import Counter

LOG_DIR = "/var/log/hw-error-monitor"
JSONL_PATH = os.path.join(LOG_DIR, "events.jsonl")
SUMMARY_PATH = os.path.join(LOG_DIR, "summary.log")

POLL_INTERVAL_SEC = 30
IPMI_EVERY_N_POLLS = 2  # every 60s
ALERT_COOLDOWN_SEC = 300

THRESHOLDS = {
    "cpu_warn_c": 72.0,
    "cpu_crit_c": 76.0,
    "nvme_warn_c": 70.0,
    "nvme_crit_c": 78.0,
    "gpu_warn_c": 75.0,
    "gpu_crit_c": 82.0,
    "sys_warn_c": 65.0,
    "v12_warn": 11.45,
    "v12_crit": 11.40,
}

DMESG_RULES = [
    ("MCE_EDAC", "WARN", re.compile(r"mce:.*hardware error|machine check|edac.*(handling mce|ce |ue |error)", re.I)),
    ("PCIE_AER", "WARN", re.compile(r"pcie.*bus error|aer:.*(corrected|uncorrected|error)|pcieport.*error", re.I)),
    ("NVME_ERR", "CRIT", re.compile(r"nvme\d+.*(error|reset|timeout|abort|i/o error)|blk_update_request.*nvme", re.I)),
    ("GPU_XID", "CRIT", re.compile(r"nvrm:.*xid|nvidia_rs.*xid|Xid \(PCI|nvidia.*(fallen off|gpu has fallen|rm_init_adapter failed)", re.I)),
    ("USB_WIFI_ERR", "WARN", re.compile(r"xhci_hcd.*(err|fail|died|timeout)|rtw_88\w*.*(err|fail|warn|timeout)|usb.*(over-current|device descriptor read.*error)", re.I)),
    ("KERNEL_CRIT", "CRIT", re.compile(r"soft lockup|hard lockup|blocked for more than \d+ seconds|oom-killer|out of memory:|kernel bug at|call trace:|segfault at", re.I)),
    # Open-driver (nvidia_rs) error lines. Known-benign RM_CONTROL status codes observed on
    # healthy hardware (0x56 polling ack, 0x57 seen twice on a working boot) are excluded;
    # "rmStatus=" is excluded by the word boundary before "status".
    ("GPU_RS_ERR", "WARN", re.compile(
        r"nvidia_rs.*(?:\brc=(?!0\b)|\bstatus=(?!0\b|0x0*1\b|0x5[67]\b)[0-9a-fx]+|"
        r"error|fail|fault|timeout|\bxid\b|fallen|offline|unrecoverable|panic)",
        re.I,
    )),
]

# Lines to ignore (normal informational boot/kernel messages)
DMESG_IGNORE = re.compile(
    r"EDAC MC: Ver:|EDAC sbridge: Seeking|EDAC MC\d+: Giving out device|EDAC sbridge:\s+Ver:|"
    r"USB disconnect, device number 1$|"
    r"nvidia_rs: module verification failed|"  # unsigned open driver: normal, taints kernel
    r"nvidia_rs: GV100 NVLink MINION",          # normal GPU bring-up line (status=0x1 is a bitmask)
    re.I,
)


def read_int(path, default=0):
    try:
        with open(path, "r") as f:
            return int(f.read().strip())
    except Exception:
        return default


def read_str(path, default=""):
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except Exception:
        return default


def find_hwmons():
    res = {"coretemp": [], "nvme": []}
    for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        name = read_str(os.path.join(h, "name"))
        if name == "coretemp":
            res["coretemp"].append(h)
        elif name == "nvme":
            res["nvme"].append(h)
    return res


def get_quick_telemetry(hwmons):
    cpu_max = 0.0
    for h in hwmons["coretemp"]:
        for p in glob.glob(os.path.join(h, "temp*_input")):
            cpu_max = max(cpu_max, read_int(p) / 1000.0)
    nvme_max = 0.0
    for h in hwmons["nvme"]:
        nvme_max = max(nvme_max, read_int(os.path.join(h, "temp1_input")) / 1000.0)
    gpu_c = None
    gpu_pcie = None
    gpu_power_w = None
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=temperature.gpu,pcie.link.gen.current,pcie.link.width.current,power.draw", "--format=csv,noheader,nounits"],
            text=True, timeout=4, stderr=subprocess.DEVNULL
        ).strip()
        if out:
            parts = [x.strip() for x in out.splitlines()[0].split(",")]
            gpu_c = float(parts[0])
            gpu_pcie = f"Gen{parts[1]}x{parts[2]}"
            if len(parts) > 3:
                gpu_power_w = parse_smi_num(parts[3])
    except Exception:
        pass
    load1 = read_str("/proc/loadavg").split()[0] if os.path.exists("/proc/loadavg") else "?"
    return {
        "cpu_max_c": round(cpu_max, 1),
        "nvme_c": round(nvme_max, 1),
        "gpu_c": gpu_c,
        "gpu_pcie": gpu_pcie,
        "gpu_power_w": gpu_power_w,
        "load1": load1,
    }


def parse_smi_num(s):
    """Parse nvidia-smi numeric field; 'N/A'/'[Not Supported]'/'[N/A]' -> None."""
    s = (s or "").strip()
    if not s or s[0] == "[" or not re.search(r"[0-9]", s):
        return None
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def gpu_driver_kind():
    if os.path.isdir("/sys/module/nvidia_rs"):
        return "nvidia_rs (open)"
    if os.path.isdir("/sys/module/nvidia"):
        return "nvidia (proprietary)"
    return "unknown"


def read_gpu_diag():
    """ECC error counters + power via nvidia-smi CSV. None if GPU/driver unavailable."""
    fields = (
        "ecc.errors.uncorrected.volatile.device_memory,"
        "ecc.errors.corrected.volatile.device_memory,"
        "ecc.errors.uncorrected.aggregate.device_memory,"
        "ecc.errors.corrected.aggregate.device_memory,"
        "power.draw,power.limit"
    )
    try:
        out = subprocess.check_output(
            ["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
            text=True, timeout=4, stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return None
    if not out:
        return None
    parts = [x.strip() for x in out.splitlines()[0].split(",")]
    if len(parts) < 6:
        return None
    return {
        "ecc_v_sbe": int(parse_smi_num(parts[0]) or 0),
        "ecc_v_dbe": int(parse_smi_num(parts[1]) or 0),
        "ecc_a_sbe": int(parse_smi_num(parts[2]) or 0),
        "ecc_a_dbe": int(parse_smi_num(parts[3]) or 0),
        "power_draw_w": parse_smi_num(parts[4]),
        "power_limit_w": parse_smi_num(parts[5]),
    }


def read_gpu_page_retirement():
    """Retired pages + pending blacklist via 'nvidia-smi -q -d PAGE_RETIREMENT'
    (CSV 'retired_pages.*' fields are not supported by the nvidia_rs userspace stack)."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "-q", "-d", "PAGE_RETIREMENT"],
            text=True, timeout=6, stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None
    res = {}
    m = re.search(r"Single Bit ECC\s*:\s*(\d+)", out)
    if m:
        res["retired_sbe"] = int(m.group(1))
    m = re.search(r"Double Bit ECC\s*:\s*(\d+)", out)
    if m:
        res["retired_dbe"] = int(m.group(1))
    m = re.search(r"Pending Page Blacklist\s*:\s*(\w+)", out)
    if m:
        res["pending_blacklist"] = m.group(1).lower() == "yes"
    return res or None


GPU_BDF = None


def find_gpu_bdf():
    global GPU_BDF
    if GPU_BDF is not None:
        return GPU_BDF or None
    try:
        out = subprocess.check_output(["lspci"], text=True, timeout=5, stderr=subprocess.DEVNULL)
    except Exception:
        GPU_BDF = ""
        return None
    for line in out.splitlines():
        if re.search(r"nvidia", line, re.I) and re.search(r"3D controller|VGA compatible", line, re.I):
            GPU_BDF = line.split()[0]
            return GPU_BDF
    GPU_BDF = ""
    return None


def read_gpu_pcie_health(bdf):
    """Parse lspci -vvv for the GPU: LnkCap/LnkSta and AER status flags."""
    try:
        out = subprocess.check_output(
            ["lspci", "-s", bdf, "-vvv"], text=True, timeout=5, stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None
    res = {}
    def gen_label(gts):
        g = float(gts)
        return {2.5: "Gen1", 5.0: "Gen2", 8.0: "Gen3", 16.0: "Gen4"}.get(g, f"Gen{g}GT/s")

    m = re.search(r"LnkCap:.*Speed ([0-9.]+)GT/s, Width x(\d+)", out)
    if m:
        res["lnkcap"] = f"{gen_label(m.group(1))}x{m.group(2)}"
        res["cap_width"] = int(m.group(2))
    m = re.search(r"LnkSta:\s*Speed ([0-9.]+)GT/s, Width x(\d+)", out)
    if m:
        res["lnksta"] = f"{gen_label(m.group(1))}x{m.group(2)}"
        res["sta_width"] = int(m.group(2))
    for key, pat in (("aer_ce", r"CESta:\s*(.+)"), ("aer_ue", r"UESta:\s*(.+)"), ("dev_sta", r"DevSta:\s*(.+)")):
        m = re.search(pat, out)
        if m:
            flags = [f.strip() for f in m.group(1).split() if f.endswith("+")]
            res[key] = flags
    return res or None


def read_edac_counts():
    counts = {}
    for mc_dir in sorted(glob.glob("/sys/devices/system/edac/mc/mc*")):
        mc = os.path.basename(mc_dir)
        counts[f"{mc}.ce"] = read_int(os.path.join(mc_dir, "ce_count"))
        counts[f"{mc}.ue"] = read_int(os.path.join(mc_dir, "ue_count"))
        for dimm_dir in sorted(glob.glob(os.path.join(mc_dir, "dimm*"))):
            lbl = read_str(os.path.join(dimm_dir, "dimm_label"), os.path.basename(dimm_dir))
            counts[f"{mc}.{os.path.basename(dimm_dir)}({lbl}).ce"] = read_int(os.path.join(dimm_dir, "dimm_ce_count"))
    return counts


def read_throttle_counts():
    pkg = 0
    core = 0
    seen_pkgs = set()
    for cpu_dir in sorted(glob.glob("/sys/devices/system/cpu/cpu[0-9]*")):
        pkg_id = read_int(os.path.join(cpu_dir, "topology/physical_package_id"), -1)
        if pkg_id not in seen_pkgs:
            seen_pkgs.add(pkg_id)
            pkg += read_int(os.path.join(cpu_dir, "thermal_throttle/package_throttle_count"))
        core += read_int(os.path.join(cpu_dir, "thermal_throttle/core_throttle_count"))
    return {"pkg_throttle": pkg, "core_throttle": core}


def read_ipmi_vitals():
    try:
        out = subprocess.check_output(["ipmitool", "sdr", "list"], text=True, timeout=10, stderr=subprocess.DEVNULL)
        res = {}
        for line in out.splitlines():
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 2 or parts[1] == "no reading":
                continue
            k, v = parts[0], parts[1]
            if k in ("12V", "System Temp", "PCH Temp", "CPU1 Temp", "CPU2 Temp", "VTT") or k.startswith("VDIMM"):
                m = re.search(r"([0-9]+[.,][0-9]+|[0-9]+)", v)
                if m:
                    res[k] = float(m.group(1).replace(",", "."))
        return res
    except Exception:
        return {}


def read_wifi_iface():
    for path in sorted(glob.glob("/sys/class/net/wl*")):
        iface = os.path.basename(path)
        return {
            "iface": iface,
            "state": read_str(os.path.join(path, "operstate"), "unknown"),
            "rx_errors": read_int(os.path.join(path, "statistics/rx_errors")),
            "tx_errors": read_int(os.path.join(path, "statistics/tx_errors")),
            "rx_dropped": read_int(os.path.join(path, "statistics/rx_dropped")),
            "tx_dropped": read_int(os.path.join(path, "statistics/tx_dropped")),
        }
    return None


class EventLogger:
    def __init__(self):
        os.makedirs(LOG_DIR, exist_ok=True)
        self.lock = threading.Lock()

        self.jsonl_logger = logging.getLogger("hw_jsonl")
        self.jsonl_logger.setLevel(logging.INFO)
        jh = RotatingFileHandler(JSONL_PATH, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8")
        jh.setFormatter(logging.Formatter("%(message)s"))
        self.jsonl_logger.addHandler(jh)

        self.summary_logger = logging.getLogger("hw_summary")
        self.summary_logger.setLevel(logging.INFO)
        sh = RotatingFileHandler(SUMMARY_PATH, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8")
        sh.setFormatter(logging.Formatter("%(message)s"))
        self.summary_logger.addHandler(sh)

    def emit(self, level, category, message, details=None, telemetry=None):
        ts = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        event = {
            "ts": ts,
            "level": level,
            "category": category,
            "message": message,
        }
        if details:
            event["details"] = details
        if telemetry:
            event["telemetry"] = telemetry
        line = json.dumps(event, ensure_ascii=False)
        tel_str = ""
        if telemetry:
            tel_str = f" [CPU={telemetry.get('cpu_max_c')}C NVMe={telemetry.get('nvme_c')}C GPU={telemetry.get('gpu_c')}C load={telemetry.get('load1')}]"
        human = f"{ts} [{level:4s}] [{category}] {message}{tel_str}"
        with self.lock:
            self.jsonl_logger.info(line)
            self.summary_logger.info(human)
        print(human, flush=True)


def parse_dmesg_details(category, line):
    details = {}
    if category in ("GPU_XID", "GPU_RS_ERR"):
        m = re.search(r"Xid\s*(?:\(([^)]*)\))?\s*:?\s*(\d+)", line, re.I)
        if m:
            details["xid"] = m.group(2)
            if m.group(1):
                details["xid_context"] = m.group(1)
        m = re.search(r"(?:PCI bus|PCI Bus)\s*:?\s*([0-9a-fA-F:.]+)", line)
        if m:
            details["pci_bdf"] = m.group(1)
    if category == "MCE_EDAC":
        for key, pat in (
            ("page", r"page:(0x[0-9a-f]+)"),
            ("offset", r"offset:(0x[0-9a-f]+)"),
            ("rank", r"rank:(\d+)"),
            ("dimm", r"(CPU_SrcID#\d+_Ha#\d+_Chan#\d+_DIMM#\d+)"),
            ("err_code", r"err_code:([0-9a-f:]+)"),
        ):
            m = re.search(pat, line, re.I)
            if m:
                details[key] = m.group(1)
    return details


def classify_dmesg_line(line):
    if DMESG_IGNORE.search(line):
        return None
    for cat, lvl, rx in DMESG_RULES:
        if rx.search(line):
            # Escalate UE memory errors to CRIT
            if cat == "MCE_EDAC" and re.search(r"\bUE\b|uncorrected", line, re.I):
                lvl = "CRIT"
            return cat, lvl
    return None


def log_boot_snapshot(ev_log, hwmons):
    tsc = ""
    try:
        tsc = subprocess.check_output("dmesg | grep -i 'refined tsc' | head -n 1 || true", shell=True, text=True).strip()
    except Exception:
        pass
    cmdline = read_str("/proc/cmdline")
    ipmi = read_ipmi_vitals()
    edac = read_edac_counts()
    tel = get_quick_telemetry(hwmons)
    driver = gpu_driver_kind()
    gpu_diag = read_gpu_diag()
    retirement = read_gpu_page_retirement()
    gpu_diag_full = None
    if gpu_diag or retirement:
        gpu_diag_full = dict(gpu_diag or {})
        gpu_diag_full.update(retirement or {})
    bdf = find_gpu_bdf()
    pci_link = None
    if bdf:
        pci_link = read_gpu_pcie_health(bdf)
        if pci_link:
            pci_link["bdf"] = bdf
            pci_link["driver"] = driver
    gpu_msg = "GPU=n/a"
    if gpu_diag_full:
        gpu_msg = (
            f"GPU ECC: SBE={gpu_diag_full.get('ecc_v_sbe')}/{gpu_diag_full.get('ecc_a_sbe')} "
            f"DBE={gpu_diag_full.get('ecc_v_dbe')}/{gpu_diag_full.get('ecc_a_dbe')} "
            f"Retired={gpu_diag_full.get('retired_sbe')}/{gpu_diag_full.get('retired_dbe')}"
        )
    elif tel.get("gpu_c") is not None:
        gpu_msg = f"GPU={tel.get('gpu_pcie')}"
    ev_log.emit(
        "INFO",
        "BOOT_SNAPSHOT",
        f"Monitor started | {tsc or 'tsc unknown'} | VDIMM={ipmi.get('VDIMM AB')}V 12V={ipmi.get('12V')}V | {gpu_msg} driver={driver}",
        details={
            "tsc": tsc,
            "cmdline": cmdline,
            "ipmi": ipmi,
            "edac_initial": {k: v for k, v in edac.items() if k.endswith((".ce", ".ue")) and "(" not in k},
            "ncpu": os.cpu_count(),
            "gpu_diag": gpu_diag_full,
            "pci_link": pci_link,
            "driver": driver,
        },
        telemetry=tel,
    )


def dmesg_watcher(ev_log, hwmons, stop_evt):
    rs_last_emit = 0.0
    rs_repeat = 0
    rs_last_line = ""
    # First scan existing dmesg ring buffer once, then follow live
    try:
        proc = subprocess.Popen(
            ["dmesg", "--follow", "--time-format=iso"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
    except Exception as e:
        ev_log.emit("CRIT", "MONITOR_ERR", f"Failed to start dmesg watcher: {e}")
        return

    while not stop_evt.is_set():
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                break
            time.sleep(0.2)
            continue
        line = line.strip()
        if not line:
            continue
        hit = classify_dmesg_line(line)
        if hit:
            cat, lvl = hit
            details = parse_dmesg_details(cat, line)
            if cat == "GPU_RS_ERR":
                now = time.monotonic()
                if line == rs_last_line:
                    rs_repeat += 1
                else:
                    rs_last_line = line
                    rs_repeat = 1
                if now - rs_last_emit >= ALERT_COOLDOWN_SEC:
                    rs_last_emit = now
                    details = dict(details or {})
                    details["repeat"] = rs_repeat
                    ev_log.emit(lvl, cat, line, details=details, telemetry=get_quick_telemetry(hwmons))
                continue
            ev_log.emit(lvl, cat, line, details=details or None, telemetry=get_quick_telemetry(hwmons))

    try:
        proc.terminate()
    except Exception:
        pass


def poller_loop(ev_log, hwmons, stop_evt):
    prev_edac = read_edac_counts()
    prev_thr = read_throttle_counts()
    prev_wifi = read_wifi_iface()
    prev_gpu_diag = None
    prev_retired = None
    prev_pcie_ok = None
    gpu_diag_err_last = 0.0
    last_alert = {}
    poll_num = 0

    def can_alert(key):
        now = time.monotonic()
        if now - last_alert.get(key, 0) >= ALERT_COOLDOWN_SEC:
            last_alert[key] = now
            return True
        return False

    while not stop_evt.wait(POLL_INTERVAL_SEC):
        poll_num += 1
        tel = get_quick_telemetry(hwmons)

        # 1. EDAC ECC delta
        curr_edac = read_edac_counts()
        for k, val in curr_edac.items():
            prev = prev_edac.get(k, 0)
            if val > prev:
                delta = val - prev
                lvl = "CRIT" if k.endswith(".ue") else "WARN"
                cat = "ECC_UE" if lvl == "CRIT" else "ECC_CE"
                ev_log.emit(lvl, cat, f"EDAC counter increased: {k} +{delta} (total={val})", details={"counter": k, "delta": delta, "total": val}, telemetry=tel)
        prev_edac = curr_edac

        # 2. CPU thermal throttle delta
        curr_thr = read_throttle_counts()
        for k in ("pkg_throttle", "core_throttle"):
            if curr_thr[k] > prev_thr.get(k, 0):
                delta = curr_thr[k] - prev_thr[k]
                ev_log.emit("CRIT", "CPU_THROTTLE", f"{k} increased by +{delta} (total={curr_thr[k]})", details={"counter": k, "delta": delta, "total": curr_thr[k]}, telemetry=tel)
        prev_thr = curr_thr

        # 3. Temperature thresholds
        if tel["cpu_max_c"] >= THRESHOLDS["cpu_crit_c"] and can_alert("cpu_crit"):
            ev_log.emit("CRIT", "THERMAL_CPU", f"CPU temperature critical: {tel['cpu_max_c']}C >= {THRESHOLDS['cpu_crit_c']}C", telemetry=tel)
        elif tel["cpu_max_c"] >= THRESHOLDS["cpu_warn_c"] and can_alert("cpu_warn"):
            ev_log.emit("WARN", "THERMAL_CPU", f"CPU temperature high: {tel['cpu_max_c']}C >= {THRESHOLDS['cpu_warn_c']}C", telemetry=tel)

        if tel["nvme_c"] >= THRESHOLDS["nvme_crit_c"] and can_alert("nvme_crit"):
            ev_log.emit("CRIT", "THERMAL_NVME", f"NVMe temperature critical: {tel['nvme_c']}C >= {THRESHOLDS['nvme_crit_c']}C", telemetry=tel)
        elif tel["nvme_c"] >= THRESHOLDS["nvme_warn_c"] and can_alert("nvme_warn"):
            ev_log.emit("WARN", "THERMAL_NVME", f"NVMe temperature high: {tel['nvme_c']}C >= {THRESHOLDS['nvme_warn_c']}C", telemetry=tel)

        if tel["gpu_c"] is not None:
            if tel["gpu_c"] >= THRESHOLDS["gpu_crit_c"] and can_alert("gpu_crit"):
                ev_log.emit("CRIT", "THERMAL_GPU", f"GPU temperature critical: {tel['gpu_c']}C >= {THRESHOLDS['gpu_crit_c']}C", telemetry=tel)
            elif tel["gpu_c"] >= THRESHOLDS["gpu_warn_c"] and can_alert("gpu_warn"):
                ev_log.emit("WARN", "THERMAL_GPU", f"GPU temperature high: {tel['gpu_c']}C >= {THRESHOLDS['gpu_warn_c']}C", telemetry=tel)

        # 3b. GPU ECC / page retirement deltas (nvidia-smi; driver-down -> dmesg rules cover it)
        if poll_num == 1:
            prev_gpu_diag = read_gpu_diag()
            prev_retired = read_gpu_page_retirement()
        curr_gpu_diag = read_gpu_diag()
        if curr_gpu_diag is None:
            now = time.monotonic()
            if now - gpu_diag_err_last >= ALERT_COOLDOWN_SEC:
                gpu_diag_err_last = now
                ev_log.emit("WARN", "GPU_DIAG_ERR", "GPU diagnostics unavailable (nvidia-smi query failed; driver down?)", telemetry=tel)
        else:
            if prev_gpu_diag is not None:
                for key, cat, lvl in (
                    ("ecc_v_sbe", "GPU_ECC_CE", "WARN"),
                    ("ecc_v_dbe", "GPU_ECC_UE", "CRIT"),
                    ("ecc_a_sbe", "GPU_ECC_CE", "WARN"),
                    ("ecc_a_dbe", "GPU_ECC_UE", "CRIT"),
                ):
                    delta = curr_gpu_diag[key] - prev_gpu_diag.get(key, 0)
                    if delta > 0:
                        ev_log.emit(
                            lvl, cat,
                            f"GPU ECC counter increased: {key} +{delta} (total={curr_gpu_diag[key]})",
                            details={"counter": key, "delta": delta, "total": curr_gpu_diag[key],
                                     "power_draw_w": curr_gpu_diag.get("power_draw_w")},
                            telemetry=tel,
                        )
            prev_gpu_diag = curr_gpu_diag

        if poll_num % 10 == 0:
            curr_retired = read_gpu_page_retirement()
            if curr_retired:
                if prev_retired:
                    for key in ("retired_sbe", "retired_dbe"):
                        if curr_retired.get(key, 0) > prev_retired.get(key, 0):
                            delta = curr_retired[key] - prev_retired.get(key, 0)
                            ev_log.emit("WARN", "GPU_PAGE_RETIREMENT", f"GPU retired pages increased: {key} +{delta} (total={curr_retired[key]})",
                                        details={key: curr_retired[key], "delta": delta}, telemetry=tel)
                    if curr_retired.get("pending_blacklist") and not prev_retired.get("pending_blacklist"):
                        ev_log.emit("CRIT", "GPU_PAGE_RETIREMENT", "GPU pending page blacklist active",
                                    details=curr_retired, telemetry=tel)
                prev_retired = curr_retired

        # 3c. PCIe link health via lspci AER/LnkSta (every ~60s)
        if poll_num % 2 == 1:
            bdf = find_gpu_bdf()
            if bdf:
                pcie = read_gpu_pcie_health(bdf)
                if pcie:
                    ce = pcie.get("aer_ce") or []
                    ue = (pcie.get("aer_ue") or []) + [f for f in (pcie.get("dev_sta") or []) if "FatalErr" in f or "NonFatalErr" in f]
                    if ce and can_alert("gpu_aer_ce"):
                        ev_log.emit("WARN", "GPU_PCIE_AER_CE", f"GPU PCIe correctable AER errors on {bdf}: {' '.join(ce)}",
                                    details={"bdf": bdf, "flags": ce}, telemetry=tel)
                    if ue and can_alert("gpu_aer_ue"):
                        ev_log.emit("CRIT", "GPU_PCIE_AER_UE", f"GPU PCIe uncorrectable AER errors on {bdf}: {' '.join(ue)}",
                                    details={"bdf": bdf, "flags": ue}, telemetry=tel)
                    if prev_pcie_ok is None:
                        if pcie.get("sta_width"):
                            prev_pcie_ok = pcie["sta_width"]
                    elif pcie.get("sta_width") and pcie["sta_width"] < prev_pcie_ok and can_alert("gpu_link"):
                        ev_log.emit("WARN", "GPU_PCIE_LINK",
                                    f"GPU PCIe link degraded at runtime: {pcie.get('lnksta')} (baseline was x{prev_pcie_ok})",
                                    details=pcie, telemetry=tel)
                elif can_alert("gpu_lspci"):
                    ev_log.emit("WARN", "GPU_PCIE_LINK_ERR", f"lspci query failed for GPU {bdf}", telemetry=tel)

        # 4. Wi-Fi stats
        curr_wifi = read_wifi_iface()
        if curr_wifi:
            if curr_wifi["state"] != "up" and can_alert("wifi_down"):
                ev_log.emit("WARN", "WIFI_LINK", f"Wi-Fi {curr_wifi['iface']} state={curr_wifi['state']}", details=curr_wifi, telemetry=tel)
            if prev_wifi:
                for stat in ("rx_errors", "tx_errors"):
                    if curr_wifi[stat] > prev_wifi.get(stat, 0):
                        delta = curr_wifi[stat] - prev_wifi[stat]
                        ev_log.emit("WARN", "WIFI_ERR", f"Wi-Fi {curr_wifi['iface']} {stat} +{delta} (total={curr_wifi[stat]})", details=curr_wifi, telemetry=tel)
            prev_wifi = curr_wifi

        # 5. IPMI voltages & System Temp (every 60s)
        if poll_num % IPMI_EVERY_N_POLLS == 0:
            ipmi = read_ipmi_vitals()
            v12 = ipmi.get("12V")
            if v12 is not None:
                if v12 < THRESHOLDS["v12_crit"] and can_alert("v12_crit"):
                    ev_log.emit("CRIT", "POWER_12V", f"12V rail critical droop: {v12}V < {THRESHOLDS['v12_crit']}V", details=ipmi, telemetry=tel)
                elif v12 < THRESHOLDS["v12_warn"] and can_alert("v12_warn"):
                    ev_log.emit("WARN", "POWER_12V", f"12V rail low: {v12}V < {THRESHOLDS['v12_warn']}V", details=ipmi, telemetry=tel)
            sys_t = ipmi.get("System Temp")
            if sys_t is not None and sys_t >= THRESHOLDS["sys_warn_c"] and can_alert("sys_temp"):
                ev_log.emit("WARN", "THERMAL_SYS", f"System Temp high: {sys_t}C >= {THRESHOLDS['sys_warn_c']}C", details=ipmi, telemetry=tel)


def print_report(last_n=30, category=None, errors_only=False):
    if not os.path.exists(JSONL_PATH):
        print(f"No log file yet: {JSONL_PATH}")
        return
    events = []
    with open(JSONL_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            if category and ev.get("category") != category:
                continue
            if errors_only and ev.get("level") == "INFO":
                continue
            events.append(ev)

    counts = Counter((e.get("level", "?"), e.get("category", "?")) for e in events)
    print(f"=== HW Error Monitor Report ({JSONL_PATH}) ===")
    print(f"Total matching events: {len(events)}")
    for (lvl, cat), cnt in counts.most_common():
        print(f"  [{lvl:4s}] {cat:18s}: {cnt}")
    print(f"\n--- Last {min(last_n, len(events))} events ---")
    for e in events[-last_n:]:
        tel = e.get("telemetry") or {}
        tstr = f" [CPU={tel.get('cpu_max_c')}C GPU={tel.get('gpu_c')}C]" if tel else ""
        print(f"{e.get('ts')} [{e.get('level'):4s}] [{e.get('category')}] {e.get('message')}{tstr}")


def main():
    parser = argparse.ArgumentParser(description="Hardware & Overclocking Error Monitor")
    parser.add_argument("--report", action="store_true", help="Show summary report from logged events")
    parser.add_argument("--last", type=int, default=30, help="Number of recent events to show in report")
    parser.add_argument("--cat", type=str, default=None, help="Filter report by category")
    parser.add_argument("--errors-only", action="store_true", help="Exclude INFO/BOOT_SNAPSHOT from report")
    args = parser.parse_args()

    if args.report:
        print_report(last_n=args.last, category=args.cat, errors_only=args.errors_only)
        return

    hwmons = find_hwmons()
    ev_log = EventLogger()
    stop_evt = threading.Event()

    def handle_sig(signum, frame):
        stop_evt.set()

    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)

    log_boot_snapshot(ev_log, hwmons)

    t_dmesg = threading.Thread(target=dmesg_watcher, args=(ev_log, hwmons, stop_evt), daemon=True)
    t_poll = threading.Thread(target=poller_loop, args=(ev_log, hwmons, stop_evt), daemon=True)
    t_dmesg.start()
    t_poll.start()

    while not stop_evt.is_set():
        stop_evt.wait(1.0)

    t_dmesg.join(timeout=3)
    t_poll.join(timeout=3)


if __name__ == "__main__":
    main()
