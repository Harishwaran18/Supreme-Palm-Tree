# One-shot installer for PalmLink on Windows.
# Usage:  powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

function Info($message) { Write-Host "==> $message" -ForegroundColor Cyan }
function Warn($message) { Write-Host "warning: $message" -ForegroundColor Yellow }

Info 'checking Python'
$python = $null
$pythonArgs = @()
foreach ($candidate in @('python', 'py')) {
    if (-not (Get-Command $candidate -ErrorAction SilentlyContinue)) { continue }
    $probe = if ($candidate -eq 'py') { @('-3', '-c', 'import sys; raise SystemExit(sys.version_info < (3, 10))') }
             else { @('-c', 'import sys; raise SystemExit(sys.version_info < (3, 10))') }
    & $candidate @probe 2>$null
    if ($LASTEXITCODE -eq 0) {
        $python = $candidate
        $pythonArgs = if ($candidate -eq 'py') { @('-3') } else { @() }
        break
    }
}
if (-not $python) {
    throw 'Python 3.10 or newer not found. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH") and run this again.'
}
Info ((& $python @pythonArgs --version) + " at " + (Get-Command $python).Source)

Info 'creating virtual environment in .venv'
if (-not (Test-Path '.venv')) {
    & $python @pythonArgs -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'could not create .venv' }
}
$venvPython = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    throw '.venv exists but has no interpreter. Delete the .venv folder and run this script again.'
}

Info 'installing PalmLink (this pulls FastAPI, uvicorn, pydantic, pillow)'
& $venvPython -m pip install --quiet --upgrade pip
& $venvPython -m pip install --quiet -e '.[jpeg]'
if ($LASTEXITCODE -ne 0) { throw 'pip install failed — see docs/TROUBLESHOOTING.md' }

Info 'checking adb'
if (Get-Command adb -ErrorAction SilentlyContinue) {
    Info ((adb version | Select-Object -First 1))
} else {
    Warn 'adb is not on PATH. Install Android platform-tools, then reopen the terminal:'
    Write-Host '    winget install Google.PlatformTools'
    Write-Host '    or download https://developer.android.com/tools/releases/platform-tools and add the folder to PATH'
}

if (-not (Get-Command scrcpy -ErrorAction SilentlyContinue)) {
    Warn 'scrcpy is not installed — the browser mirror still works at 2-10 fps.'
}

Write-Host ''
Write-Host 'PalmLink is installed.' -ForegroundColor Cyan
Write-Host ''
Write-Host 'Next steps:'
Write-Host ''
Write-Host '  .\.venv\Scripts\palmlink.exe doctor          # verify adb and list your phone'
Write-Host '  .\.venv\Scripts\palmlink.exe serve --open    # start the app and open the UI'
Write-Host ''
Write-Host 'Or activate the environment once per terminal:'
Write-Host ''
Write-Host '  .\.venv\Scripts\Activate.ps1'
Write-Host '  palmlink serve --open'
Write-Host ''
Write-Host 'Enable USB debugging on the phone first: docs/SETUP-ANDROID.md'
Write-Host 'Stuck on an error? docs/TROUBLESHOOTING.md'
