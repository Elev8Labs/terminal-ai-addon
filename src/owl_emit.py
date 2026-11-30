#!/usr/bin/env python3
import argparse
import json
import os
import sys

from recommendation_engine import record_command_usage


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except FileNotFoundError:
        return ""


def read_offset(path):
    raw = read_text(path).strip() or "0"
    try:
        return max(int(raw), 0)
    except ValueError:
        return 0


def slice_output(log_path, offset):
    try:
        with open(log_path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            if offset > size:
                offset = 0
            handle.seek(offset)
            data = handle.read()
    except FileNotFoundError:
        return "", 0

    text = data.decode("utf-8", errors="replace")
    return text, offset + len(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", required=True)
    args = parser.parse_args()

    session = args.session
    cmd = read_text(os.path.join(session, "cmd")).strip()
    if not cmd:
        return 0

    lowered = cmd.lower()
    if lowered in {"owl", "owl stop", "owl start", "exit"} or lowered.startswith("owl "):
        return 0

    cwd = read_text(os.path.join(session, "cwd")).strip()
    status_raw = read_text(os.path.join(session, "status")).strip() or "0"
    try:
        status = int(status_raw)
    except ValueError:
        status = 1

    offset = read_offset(os.path.join(session, "offset"))
    output, end = slice_output(os.path.join(session, "output.log"), offset)

    # Filter out PowerShell transcript header if present
    if "Windows PowerShell transcript start" in output:
        parts = output.split("**********************")
        if len(parts) >= 3:
            output = parts[-1].strip()
        else:
            header_keys = (
                "transcript start", "Start time:", "Username:", "RunAs User:",
                "Configuration Name:", "Machine:", "Host Application:",
                "Process ID:", "PSVersion:", "PSEdition:", "PSCompatibleVersions:",
                "BuildVersion:", "CLRVersion:", "WSManStackVersion:", "**********************",
            )
            lines = [line for line in output.splitlines() if not any(k in line for k in header_keys)]
            output = "\n".join(lines).strip()

    event = {
        "cmd": cmd,
        "cwd": cwd,
        "status": status,
        "output": output,
        "log_end": end,
    }

    events_path = os.path.join(session, "events.jsonl")
    with open(events_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")

    try:
        record_command_usage(cmd)
    except Exception:
        pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
