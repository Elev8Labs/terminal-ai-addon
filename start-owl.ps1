# One-click launcher for Owl Terminal AI

$envScript = "$env:APPDATA\owl\env.ps1"
if (Test-Path $envScript) {
    . $envScript
} else {
    $env:OWL_ROOT = "$PSScriptRoot"
    $env:OWL_PYTHON = (Split-Path -Parent $PSScriptRoot) + "\.venv\Scripts\python.exe"
    $env:OWL_MODEL = "qwen3-8b"
}

$owlScript = Join-Path $env:OWL_ROOT "shell\owl.ps1"
if (Test-Path $owlScript) {
    . $owlScript
    owl start
} else {
    Write-Error "Could not find Owl script at $owlScript"
}
