# Paytm Electricity Collector — POC

This is a small proof-of-concept to verify that the Paytm web endpoint for APDCL prepaid meters can be called programmatically and the current meter balance extracted.

Requirements
- Python 3.8+
- Install dependencies:

```bash
pip install -r requirements.txt
```

Setup
1. Copy `.env.example` to `.env`.
2. In `.env` set `PAYTM_CONSUMER_NUMBER` to your consumer number (e.g. `009010046257`).
3. In your browser, open the Paytm site and copy the `Cookie` header for a valid session. Set it as `PAYTM_COOKIES` in `.env`.

Important: Do NOT commit `.env` or your cookies to git. `.env` is in `.gitignore`.

Running

```bash
python collector.py
```

Scheduling (optional)

Linux (cron)

1. Install the cron job (runs every 12 hours):

```bash
./scripts/install_cron.sh
```

This installs a cron entry that runs `scripts/run_and_log.py`, which appends a plain text log to `data/collector.txt` and records CSV results to `data/collector.csv`.

If the collector fails or returns an unexpected response, the script will attempt to remove the cron entry and create `data/stop.flag`.

Windows (Task Scheduler)

1. From an elevated PowerShell prompt you can run the installer:

```powershell
.\scripts\install_task.ps1
```

Or create the scheduled task directly (runs as SYSTEM, so it will run even when you're logged out). Replace the python path if you don't use the project's `.venv`.

```powershell
# run as Administrator
schtasks.exe /Create /TN "PaytmElectricityCollector" /TR '"F:\Gooning\paytm-electricity\\.venv\Scripts\python.exe" "F:\Gooning\paytm-electricity\scripts\run_and_log.py"' /SC HOURLY /MO 12 /RU SYSTEM /RL HIGHEST /F
```

Verify the task and view details:

```powershell
schtasks /Query /TN "PaytmElectricityCollector" /V /FO LIST
```

Run the task immediately to test:

```powershell
schtasks /Run /TN "PaytmElectricityCollector"
```

Remove the task when you no longer need it:

```powershell
schtasks /Delete /TN "PaytmElectricityCollector" /F
```

Notes:
- The scheduled command above uses the project venv at `./.venv` if present; change the path to the desired Python executable if needed.
- You must run the `schtasks` create command in an elevated (Administrator) PowerShell for `/RU SYSTEM` to succeed.
- The job writes results to `data/collector.csv` and `data/collector.txt`. On persistent failure the wrapper creates `data/stop.flag` and will try to remove the scheduled job.


Behavior
- Loads `PAYTM_CONSUMER_NUMBER` and `PAYTM_COOKIES` from `.env`.
- Sends a POST to the Paytm verify endpoint and parses JSON.
- Extracts `Current Meter Balance`, `Last Month Consumption`, and `APDCL Transaction ID`.
- Prints a short, masked summary.

Exit codes
- `0` = success
- `1` = configuration error (missing `.env` values)
- `2` = authentication/session failure (HTTP 401)
- `3` = blocked/forbidden (HTTP 403)
- `4` = unexpected Paytm response or missing fields
- `5` = network error

If the session expires, refresh cookies in your browser and update `.env` with the new `Cookie` header.

Security and limits
- This tool does not attempt to bypass Cloudflare/CAPTCHA/MFA.
- Do not use this to perform recharges or payments.
