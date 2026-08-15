#!/usr/bin/env python3
"""Run collector, append results to data/collector.txt, and disable scheduler on failure.

This script attempts to run the collector using `uv run python collector.py` if `uv` is
available, otherwise falls back to `.venv` python or system python.

On non-success (non-zero exit code or missing 'Status: SUCCESS' in output) it will:
- write a stop flag file at `data/stop.flag`
- attempt to remove a cron entry containing the marker `PAYTM_ELECTRICITY_COLLECTOR`
- attempt to remove a Windows scheduled task named `PaytmElectricityCollector`

Use `scripts/install_cron.sh` or `scripts/install_task.ps1` to create the scheduled job.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import csv
import re
from datetime import datetime


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
LOG_FILE = os.path.join(DATA_DIR, "collector.txt")
CSV_FILE = os.path.join(DATA_DIR, "collector.csv")
STOP_FLAG = os.path.join(DATA_DIR, "stop.flag")


def ensure_data_dir() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)


def run_collector() -> subprocess.CompletedProcess:
    # Prefer uv if available
    cmd_options = [
        ("uv", ["uv", "run", "python", "collector.py"]),
        ("venv", [os.path.join(ROOT, ".venv", "Scripts", "python"), "collector.py"]),
        ("venv_unix", [os.path.join(ROOT, ".venv", "bin", "python"), "collector.py"]),
        ("python", [sys.executable, os.path.join(ROOT, "collector.py")]),
        ("python_sys", ["python", os.path.join(ROOT, "collector.py")]),
    ]

    last_exc = None
    for name, cmd in cmd_options:
        try:
            # check command exists for uv and python paths
            if name == "uv":
                if shutil.which("uv") is None:
                    continue
            if name.startswith("venv"):
                if not os.path.exists(cmd[0]):
                    continue
            # run
            proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=120)
            return proc
        except Exception as exc:
            last_exc = exc
            continue
    raise RuntimeError(f"Failed to run collector (last error: {last_exc})")


def sanitize_snippet(s: str, max_len: int = 200) -> str:
    snippet = (s or "")[:max_len]
    # redact long tokens (naive): sequences of 10+ non-space chars
    return re.sub(r"[^\s]{10,}", "<REDACTED>", snippet)


def append_text_log(text: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{ts}]\n")
        f.write(text)
        f.write("\n" + ("-" * 40) + "\n")


def remove_cron_entry() -> None:
    try:
        # Read current crontab
        proc = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        if proc.returncode != 0:
            return
        lines = proc.stdout.splitlines()
        new_lines = [l for l in lines if "PAYTM_ELECTRICITY_COLLECTOR" not in l]
        # Write new crontab
        p = subprocess.Popen(["crontab", "-"], stdin=subprocess.PIPE, text=True)
        p.communicate("\n".join(new_lines) + "\n")
    except Exception:
        pass


def remove_windows_task() -> None:
    try:
        subprocess.run(["schtasks", "/Delete", "/TN", "PaytmElectricityCollector", "/F"], capture_output=True)
    except Exception:
        pass


def main() -> None:
    ensure_data_dir()
    try:
        proc = run_collector()
    except Exception as exc:
        append_log(f"ERROR: failed to start collector: {exc}")
        # create stop flag
        open(STOP_FLAG, "w").close()
        # try to remove scheduled jobs
        remove_cron_entry()
        remove_windows_task()
        sys.exit(1)

    out = proc.stdout or ""
    err = proc.stderr or ""
    rc = proc.returncode

    # write raw text log (sanitized snippet)
    append_text_log(f"Return code: {rc}\nSTDOUT:\n{sanitize_snippet(out, 1000)}\nSTDERR:\n{sanitize_snippet(err, 1000)}")

    # Parse key fields from stdout for CSV
    def extract_field(pattern, text):
        m = re.search(pattern, text, re.IGNORECASE)
        return m.group(1).strip() if m else ""

    status = "SUCCESS" if (rc == 0 and re.search(r"Status:\s*SUCCESS", out, re.IGNORECASE)) else "FAIL"
    consumer_masked = extract_field(r"Consumer:\s*(\S+)", out)
    operator = extract_field(r"Operator:\s*(.+)", out)
    current_balance = extract_field(r"Current Meter Balance:\s*₹?([0-9.,]+)", out)
    last_month = extract_field(r"Last Month Consumption:\s*([0-9.,]+)", out)
    txid = extract_field(r"APDCL Transaction ID:\s*(\S+)", out)

    # write CSV (create header if missing)
    header = [
        "timestamp",
        "return_code",
        "status",
        "consumer_masked",
        "operator",
        "current_meter_balance",
        "last_month_consumption",
        "apdcl_transaction_id",
        "stdout_snippet",
    ]

    row = [
        datetime.now().isoformat(),
        str(rc),
        status,
        consumer_masked,
        operator,
        current_balance,
        last_month,
        txid,
        sanitize_snippet(out, 500),
    ]

    write_header = not os.path.exists(CSV_FILE)
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as csvf:
        writer = csv.writer(csvf)
        if write_header:
            writer.writerow(header)
        writer.writerow(row)

    # If failure, create stop flag and remove scheduled jobs
    if status != "SUCCESS":
        append_text_log("Collector did not return expected SUCCESS. Disabling scheduled job.")
        open(STOP_FLAG, "w").close()
        remove_cron_entry()
        remove_windows_task()
        sys.exit(2)

    sys.exit(0)


if __name__ == "__main__":
    main()
