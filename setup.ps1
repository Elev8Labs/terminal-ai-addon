# Owl Terminal AI — Automated One-Click Setup for Windows PowerShell
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$setupPy = Join-Path $scriptDir "setup.py"

$python = "python"
if (Test-Path (Join-Path $scriptDir ".venv\Scripts\python.exe")) {
    $python = Join-Path $scriptDir ".venv\Scripts\python.exe"
}

& $python $setupPy @args
