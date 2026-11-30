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

function global:Stop-OwlSidecarGracefully {
    if (-not $env:OWL_SESSION_DIR) { return }
    $stopPath = Join-Path $env:OWL_SESSION_DIR "stop"
    try { Set-Content -Path $stopPath -Value "1" -ErrorAction SilentlyContinue } catch { }
    $pidFile = Join-Path $env:OWL_SESSION_DIR "sidecar.pid"
    if (-not (Test-Path $pidFile)) { return }
    $sidecarPid = Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $sidecarPid) { return }
    for ($i = 0; $i -lt 50; $i++) {
        if (-not (Get-Process -Id ([int]$sidecarPid) -ErrorAction SilentlyContinue)) { return }
        Start-Sleep -Milliseconds 100
    }
    Stop-Process -Id ([int]$sidecarPid) -Force -ErrorAction SilentlyContinue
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
        Stop-OwlSidecarGracefully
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
    ) -PassThru -WindowStyle Hidden -WorkingDirectory (Get-Location).Path
    Set-Content -Path (Join-Path $session "sidecar.pid") -Value $sidecar.Id
    Start-Sleep -Milliseconds 250
    if ($sidecar.HasExited) {
        Write-Host "Owl window failed to open. See $session\sidecar.err"
        return
    }

    try {
        $logPath = Join-Path $session "output.log"
        Start-Transcript -Path $logPath -Append | Out-Null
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
            Stop-OwlSidecarGracefully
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
    $trackingPath = Join-Path $env:OWL_SESSION_DIR "tracking.on"
    if (-not (Test-Path $trackingPath)) {
        $log = Join-Path $env:OWL_SESSION_DIR "output.log"
        if (Test-Path $log) {
            Set-Content -Path (Join-Path $env:OWL_SESSION_DIR "offset") -Value ((Get-Item $log).Length)
        }
        $lastWhenOff = Get-History -Count 1 -ErrorAction SilentlyContinue
        if ($lastWhenOff) { $global:_OWL_LAST_HISTORY_ID = $lastWhenOff.Id }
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

if ($Action -in @("update-db", "update-rag", "sync-rag")) {
    if (-not $env:OWL_ROOT) {
        $env:OWL_ROOT = Split-Path -Parent $PSScriptRoot
    }
    $addonRoot = if ($env:OWL_ADDON_DIR -and (Test-Path $env:OWL_ADDON_DIR)) { $env:OWL_ADDON_DIR } else { Join-Path (Split-Path -Parent $env:OWL_ROOT) "Terminal_ai" }
    $scraper = Join-Path $addonRoot "src\rag_scraper.py"
    if (-not (Test-Path $scraper)) {
        Write-Host "RAG scraper not found at $scraper" -ForegroundColor Yellow
        return
    }
    $python = Get-OwlPython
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
