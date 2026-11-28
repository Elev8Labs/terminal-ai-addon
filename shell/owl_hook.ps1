param(
    [string]$Action = "start"
)

function global:Get-OwlPython {
    if ($env:OWL_PYTHON -and (Test-Path $env:OWL_PYTHON)) {
        return $env:OWL_PYTHON
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $cmd = Get-Command py -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return "python"
}

function global:Stop-OwlSession {
    if (-not $global:_OWL_ACTIVE) {
        return
    }
    $global:_OWL_ACTIVE = $false

    if ($global:_OWL_OLD_PROMPT) {
        Set-Item -Path function:prompt -Value $global:_OWL_OLD_PROMPT
        Remove-Variable _OWL_OLD_PROMPT -Scope Global -ErrorAction SilentlyContinue
    }

    try { Stop-Transcript | Out-Null } catch { }

    if ($env:OWL_SESSION_DIR) {
        $stopPath = Join-Path $env:OWL_SESSION_DIR "stop"
        try { Set-Content -Path $stopPath -Value "1" -ErrorAction SilentlyContinue } catch { }
        $pidFile = Join-Path $env:OWL_SESSION_DIR "sidecar.pid"
        if (Test-Path $pidFile) {
            $sidecarPid = (Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
            if ($sidecarPid) {
                Stop-Process -Id ([int]$sidecarPid) -Force -ErrorAction SilentlyContinue
            }
        }
        Start-Sleep -Milliseconds 150
        Remove-Item -Recurse -Force $env:OWL_SESSION_DIR -ErrorAction SilentlyContinue
    }

    if ($global:_OWL_EXIT_JOB) {
        Unregister-Event -SourceIdentifier OwlShellExit -ErrorAction SilentlyContinue
        Remove-Variable _OWL_EXIT_JOB -Scope Global -ErrorAction SilentlyContinue
    }
    Remove-Variable _OWL_LAST_HISTORY_ID -Scope Global -ErrorAction SilentlyContinue

    Remove-Item Env:OWL_SESSION_DIR -ErrorAction SilentlyContinue
    Write-Host "Owl stopped. This terminal is unchanged."
}

function global:Start-OwlSession {
    if ($global:_OWL_ACTIVE) {
        Write-Host "Owl is already watching this terminal. Type 'owl stop' or 'exit' to close it."
        return
    }

    if (-not $env:OWL_ROOT) {
        $env:OWL_ROOT = Split-Path -Parent $PSScriptRoot
    }
    $env:OWL_PYTHON = Get-OwlPython

    $session = & $env:OWL_PYTHON -c "import sys; sys.path.insert(0, r'$($env:OWL_ROOT)\src'); from paths import make_session_dir; print(make_session_dir())"
    if (-not $session) {
        $session = Join-Path $env:TEMP ("owl." + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $session | Out-Null
    }
    $env:OWL_SESSION_DIR = $session

    $python = $env:OWL_PYTHON
    $pythonw = $python -replace 'python\.exe$', 'pythonw.exe'
    if (Test-Path $pythonw) { $python = $pythonw }
    $mainPy = Join-Path $env:OWL_ROOT "main.py"
    $sidecar = Start-Process -FilePath $python -ArgumentList @(
        "`"$mainPy`"",
        "--session",
        "`"$session`"",
        "--shell-pid",
        "$PID"
    ) -PassThru -WindowStyle Hidden
    Set-Content -Path (Join-Path $session "sidecar.pid") -Value $sidecar.Id
    Start-Sleep -Milliseconds 250
    if ($sidecar.HasExited) {
        Write-Host "Owl window failed to open. See $session\sidecar.err"
        return
    }

    try {
        Start-Transcript -Path (Join-Path $session "output.log") -Append | Out-Null
        $logPath = Join-Path $session "output.log"
        if (Test-Path $logPath) {
            Set-Content -Path (Join-Path $session "offset") -Value ((Get-Item $logPath).Length)
        }
    } catch { }

    $global:_OWL_OLD_PROMPT = Get-Content function:prompt
    $global:_OWL_SKIP = $true
    $lastInit = Get-History -Count 1 -ErrorAction SilentlyContinue
    $global:_OWL_LAST_HISTORY_ID = if ($lastInit) { $lastInit.Id } else { 0 }

    function global:prompt {
        if ($global:_OWL_ACTIVE) {
            _owl_postexec
        }
        if ($global:_OWL_OLD_PROMPT) {
            & $global:_OWL_OLD_PROMPT
        } else {
            "PS $($executionContext.SessionState.Path.CurrentLocation)> "
        }
    }

    Register-EngineEvent -SourceIdentifier PowerShell.Exiting -SupportEvent -Action {
        if ($env:OWL_SESSION_DIR) {
            $pidFile = Join-Path $env:OWL_SESSION_DIR "sidecar.pid"
            if (Test-Path $pidFile) {
                $sidecarPid = (Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
                if ($sidecarPid) {
                    Stop-Process -Id ([int]$sidecarPid) -Force -ErrorAction SilentlyContinue
                }
            }
            Remove-Item -Recurse -Force $env:OWL_SESSION_DIR -ErrorAction SilentlyContinue
        }
    } | Out-Null

    $global:_OWL_ACTIVE = $true
    Write-Host "Owl is watching this terminal. AI replies open in a new window."
    Write-Host "   Type 'owl stop' to close Owl and keep this shell."
    Write-Host "   Type 'exit' to stop Owl and leave this shell."
}

function global:_owl_postexec {
    if (-not $global:_OWL_ACTIVE -or -not $env:OWL_SESSION_DIR) {
        return
    }
    $stopPath = Join-Path $env:OWL_SESSION_DIR "stop"
    if (Test-Path $stopPath) {
        Stop-OwlSession
        return
    }
    if ($global:_OWL_SKIP) {
        $global:_OWL_SKIP = $false
        return
    }
    $last = Get-History -Count 1 -ErrorAction SilentlyContinue
    if (-not $last) { return }
    if ($global:_OWL_LAST_HISTORY_ID -and ($last.Id -eq $global:_OWL_LAST_HISTORY_ID)) {
        return
    }
    $global:_OWL_LAST_HISTORY_ID = $last.Id
    $cmd = [string]$last.CommandLine
    $lower = $cmd.Trim().ToLowerInvariant()
    if ($lower -in @("owl", "owl stop", "owl start", "exit") -or $lower.StartsWith("owl ")) {
        return
    }
    Set-Content -Path (Join-Path $env:OWL_SESSION_DIR "cmd") -Value $cmd -NoNewline
    Set-Content -Path (Join-Path $env:OWL_SESSION_DIR "cwd") -Value (Get-Location).Path -NoNewline
    Set-Content -Path (Join-Path $env:OWL_SESSION_DIR "status") -Value "0" -NoNewline
    $log = Join-Path $env:OWL_SESSION_DIR "output.log"
    $offsetPath = Join-Path $env:OWL_SESSION_DIR "offset"
    $offset = 0
    if (Test-Path $log) {
        $offset = (Get-Item $log).Length
    }
    if (Test-Path $offsetPath) {
        $raw = Get-Content $offsetPath -ErrorAction SilentlyContinue
        [int]::TryParse($raw, [ref]$offset) | Out-Null
    } else {
        Set-Content -Path $offsetPath -Value "0"
    }
    & $env:OWL_PYTHON (Join-Path $env:OWL_ROOT "src\owl_emit.py") --session $env:OWL_SESSION_DIR | Out-Null
    if (Test-Path $log) {
        Set-Content -Path $offsetPath -Value ((Get-Item $log).Length)
    }
}

if ($Action -in @("update", "upgrade")) {
    Write-Host "Updating Owl to the latest version..." -ForegroundColor Cyan
    if (-not $env:OWL_ROOT) {
        $env:OWL_ROOT = Split-Path -Parent $PSScriptRoot
    }
    if (Test-Path (Join-Path $env:OWL_ROOT ".git")) {
        git -C $env:OWL_ROOT stash --quiet 2>$null
        git -C $env:OWL_ROOT pull --rebase origin main
        git -C $env:OWL_ROOT stash pop --quiet 2>$null
    }
    $python = Get-OwlPython
    & $python (Join-Path $env:OWL_ROOT "setup.py") --update
    Write-Host "✓ Owl updated successfully!" -ForegroundColor Green
    return
}

if ($Action -in @("update-db", "update-rag", "sync-rag")) {
    $python = Get-OwlPython
    $scraper = Join-Path $env:OWL_ROOT "src\rag_scraper.py"
    Write-Host "Updating Owl RAG Vector Database..." -ForegroundColor Cyan
    & $python $scraper
    return
}

if ($Action -eq "stop") {
    if (-not $global:_OWL_ACTIVE) {
        Write-Host "Owl is not running in this terminal."
        return
    }
    Stop-OwlSession
    return
}

Start-OwlSession
