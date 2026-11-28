# One-command updater for Owl RAG Vector Database
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$owlRoot = if (Test-Path (Join-Path $scriptDir "src\rag_scraper.py")) { $scriptDir } else { Join-Path $scriptDir "terminal-ai-addon" }

$python = "python"
if (Test-Path (Join-Path $scriptDir ".venv\Scripts\python.exe")) {
    $python = Join-Path $scriptDir ".venv\Scripts\python.exe"
} elseif (Test-Path (Join-Path $owlRoot ".venv\Scripts\python.exe")) {
    $python = Join-Path $owlRoot ".venv\Scripts\python.exe"
}

Write-Host "🦉 Updating Owl RAG Vector Database..." -ForegroundColor Cyan
Write-Host "Target: Python 3.12, 3.13 (docs.python.org)" -ForegroundColor Gray
& $python (Join-Path $owlRoot "src\rag_scraper.py") @args
