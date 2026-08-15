$cwd = Get-Location
$venv = Join-Path $cwd '.venv\\Scripts\\python.exe'
if (Test-Path $venv) {
    $python = (Resolve-Path $venv).Path
} else {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) { $python = $py.Source } else { $python = 'python' }
}

$script = Join-Path $cwd 'scripts\\run_and_log.py'
Write-Output "Using python: $python"

Try { schtasks.exe /Delete /TN 'PaytmElectricityCollector' /F } Catch { }

$tr = '"' + $python + '" "' + $script + '"'
Write-Output "Creating task with action: $tr"
schtasks.exe /Create /TN 'PaytmElectricityCollector' /TR $tr /SC HOURLY /MO 12 /RU SYSTEM /RL HIGHEST /F | Out-Null

Write-Output "Task created. Querying status..."
schtasks.exe /Query /TN 'PaytmElectricityCollector' /V /FO LIST
