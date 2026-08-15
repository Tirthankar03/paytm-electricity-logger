#!/usr/bin/env bash
# Install a cron job to run the collector every 12 hours.
# It creates a cron line that calls scripts/run_and_log.py and tags it with PAYTM_ELECTRICITY_COLLECTOR

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT_DIR/scripts/run_and_log.py"
PYTHON="$(which python || true)"

if [ ! -f "$SCRIPT" ]; then
  echo "run_and_log.py not found at $SCRIPT"
  exit 1
fi

CRON_MARK="# PAYTM_ELECTRICITY_COLLECTOR"
CRON_CMD="/usr/bin/env python3 '$SCRIPT'"
CRON_SCHEDULE="0 */12 * * *"
CRON_LINE="$CRON_SCHEDULE $CRON_CMD $CRON_MARK"

crontab -l 2>/dev/null | grep -F "$CRON_MARK" >/dev/null 2>&1 || (
  (crontab -l 2>/dev/null || true; echo "$CRON_LINE") | crontab -
  echo "Installed cron job: $CRON_LINE"
)

echo "To uninstall, run: crontab -l | grep -v \"$CRON_MARK\" | crontab -"
