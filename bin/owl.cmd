@echo off
set ROOT=%~dp0..
echo Owl has to attach to this PowerShell session, not replace it.
echo Install with:  python "%ROOT%\install.py"
echo Then restart PowerShell and type:  owl
exit /b 1
