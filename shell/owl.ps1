# Owl Terminal AI — loaded from the PowerShell profile after the user grants permission.

if (-not $env:OWL_ROOT) {
    $env:OWL_ROOT = Split-Path -Parent $PSScriptRoot
}

function global:owl {
    param(
        [Parameter(Position = 0)]
        [string]$Action = "start"
    )
    $hook = Join-Path $env:OWL_ROOT "shell\owl_hook.ps1"
    . $hook -Action $Action
}
