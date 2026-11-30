"""Write a private plain-text archive for a completed Owl session."""

import os
import uuid
from datetime import datetime

from consent import allowed
from paths import data_dir


def save_session_transcript(workspace_root, started_at, model_name, messages, actions, files_read, owl_actions):
    """Save chat and observed terminal activity under the local Owl data directory."""
    if not allowed("data_dir"):
        return ""
    if not messages and not actions and not files_read and not owl_actions:
        return ""

    root_dir = data_dir()
    archive_dir = os.path.join(root_dir, "conversations")
    os.makedirs(root_dir, mode=0o700, exist_ok=True)
    os.makedirs(archive_dir, mode=0o700, exist_ok=True)
    try:
        os.chmod(root_dir, 0o700)
        os.chmod(archive_dir, 0o700)
    except OSError:
        pass

    closed_at = datetime.now().astimezone()
    started_label = started_at.isoformat(timespec="seconds") if started_at else "unknown"
    filename = f"owl-session-{closed_at.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.txt"
    path = os.path.join(archive_dir, filename)

    lines = [
        "OWL SESSION TRANSCRIPT",
        f"Started: {started_label}",
        f"Closed: {closed_at.isoformat(timespec='seconds')}",
        f"Workspace read boundary: {os.path.realpath(workspace_root)} (direct files only)",
        f"Model: {model_name or 'unknown'}",
        "",
        "CONVERSATION",
    ]
    for message in messages or []:
        role = str(message.get("role", "unknown")).upper()
        content = str(message.get("content", ""))
        lines.extend((f"\n{role}:", content))

    lines.extend(("", "FILES READ BY OWL"))
    if files_read:
        lines.extend(f"- {name}" for name in sorted(set(files_read), key=str.casefold))
    else:
        lines.append("(none)")

    lines.extend(("", "TERMINAL ACTIVITY OBSERVED (commands were run by the user)"))
    if actions:
        for index, action in enumerate(actions, 1):
            lines.extend(
                (
                    f"\n[{index}] cwd={action.get('cwd', '')} exit={action.get('status', '')}",
                    f"$ {action.get('cmd', '')}",
                    str(action.get("output", "")) or "(no output)",
                )
            )
    else:
        lines.append("(none)")

    lines.extend(("", "OWL ACTIONS"))
    if owl_actions:
        lines.extend(f"- {action}" for action in owl_actions)
    else:
        lines.append("- Read only the listed direct workspace files; no model-management actions were taken.")
    lines.extend((
        "- Owl ran no command without explicit per-command user approval.",
        "- Any approved command ran once in a separate local non-interactive shell.",
        "",
    ))
    content = "\n".join(lines)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(path)
        except OSError:
            pass
        raise

    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path
