Param()

# Create a Windows Scheduled Task to run the collector every 12 hours.
# Task name: PaytmElectricityCollector

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Definition)
$script = Join-Path $root 'scripts\run_and_log.py'

if (-not (Test-Path $script)) {
    Write-Error "run_and_log.py not found at $script"
    exit 1
}

# Use schtasks for compatibility: run python with the script every 12 hours
# Prefer the project's venv python if available, otherwise use 'python' from PATH
$venvPython = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe" | Resolve-Path -ErrorAction SilentlyContinue | ForEach-Object { $_.ProviderPath }  
if ($venvPython) { $pythonExe = $venvPython } else { $pythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source; if (-not $pythonExe) { $pythonExe = 'python' } }

# Build the action command and create the task using schtasks. Run as SYSTEM so it runs whether user is logged on or not.
$taskCmd = "`"$pythonExe`" `"$script`""

# Remove existing task if present (ignore errors)
Try { schtasks.exe /Delete /TN "PaytmElectricityCollector" /F } Catch { }

# Create task to run every 12 hours as SYSTEM. /RL HIGHEST ensures elevated privileges.
schtasks.exe /Create /TN "PaytmElectricityCollector" /TR $taskCmd /SC HOURLY /MO 12 /RU SYSTEM /RL HIGHEST /F | Out-Null

Write-Output "Registered Windows Scheduled Task 'PaytmElectricityCollector' to run $script every 12 hours (as SYSTEM)."
Write-Output 'To remove: schtasks.exe /Delete /TN "PaytmElectricityCollector" /F'
