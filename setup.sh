#!/usr/bin/env bash
# Owl Terminal AI — Automated One-Click Setup for Linux & macOS
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${OWL_PYTHON:-python3}"

if [ -f "${SCRIPT_DIR}/.venv/bin/python" ]; then
    PYTHON="${SCRIPT_DIR}/.venv/bin/python"
fi

"$PYTHON" "${SCRIPT_DIR}/setup.py" "$@"
