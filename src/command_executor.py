"""Run one user-approved local shell command without accepting command chains."""

import os
import shutil
import shlex
import subprocess

MAX_COMMAND_LENGTH = 2000
MAX_OUTPUT_CHARS = 20_000


def validate_single_command(command):
    value = (command or "").strip()
    if not value or len(value) > MAX_COMMAND_LENGTH:
        return "", "Suggested command is empty or too long."
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return "", "Suggested command contains control characters and was blocked."

    quote = None
    escaped = False
    for index, char in enumerate(value):
        if char == "`":
            return "", "Backticks and command substitution are blocked in suggestions."
        if escaped:
            escaped = False
            continue
        if char == "\\" and quote != "'":
            escaped = True
            continue
        if quote:
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
        elif char in ";|&<>":
            return "", "Only one command is allowed per approval; command chains and redirection are blocked."
        elif char == "$" and index + 1 < len(value) and value[index + 1] in "({":
            return "", "Command and process substitution are blocked in suggestions."

    if quote or escaped:
        return "", "Suggested command has unbalanced quoting."
    try:
        tokens = shlex.split(value, posix=os.name != "nt")
    except ValueError:
        return "", "Suggested command could not be parsed safely."
    if not tokens:
        return "", "Suggested command is empty."
    executable = os.path.basename(tokens[0]).strip("\"'").lower()
    shell_names = {"sh", "bash", "zsh", "dash", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe"}
    if executable.startswith(("$", "%")):
        return "", "Variable-based executables are blocked in suggestions."
    for index, token in enumerate(tokens):
        nested_executable = os.path.basename(token).strip("\"'").lower()
        if nested_executable not in shell_names:
            continue
        nested_args = [arg.lower() for arg in tokens[index + 1 : index + 5]]
        if any(_is_command_string_switch(nested_executable, arg) for arg in nested_args):
            return "", "Shell command strings are blocked so one approval cannot run a command chain."
    return value, ""


def _is_command_string_switch(shell, arg):
    if shell in {"bash", "sh", "zsh", "dash"}:
        return arg in {"--command", "--command=", "-c", "-lc"} or (
            arg.startswith("-") and not arg.startswith("--") and "c" in arg[1:]
        )
    if shell in {"cmd", "cmd.exe"}:
        return arg in {"/c", "/k"}
    return arg in {"-c", "-command", "-encodedcommand", "-enc"} or arg.startswith("-command=")


def run_approved_command(command, cwd, timeout=60):
    """Execute the exact command line in a non-interactive local shell."""
    value, error = validate_single_command(command)
    if error:
        return False, error, 2

    if os.name == "nt":
        shell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not shell:
            return False, "PowerShell could not be found.", 127
        args = [shell, "-NoProfile", "-NonInteractive", "-Command", value]
    else:
        shell = shutil.which("bash") or "/bin/sh"
        if os.path.basename(shell) == "bash":
            args = [shell, "--noprofile", "--norc", "-c", value]
        else:
            args = [shell, "-c", value]

    try:
        result = subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            shell=False,
        )
        output = (result.stdout or "") + (result.stderr or "")
        if len(output) > MAX_OUTPUT_CHARS:
            output = output[:MAX_OUTPUT_CHARS] + "\n... [truncated]"
        return result.returncode == 0, output or "(no output)", result.returncode
    except subprocess.TimeoutExpired as exc:
        output = exc.stdout or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        return False, f"Command timed out after {timeout} seconds.\n{output}", 124
    except OSError as exc:
        return False, f"Could not run approved command: {exc}", 126
