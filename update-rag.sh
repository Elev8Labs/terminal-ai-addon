#!/usr/bin/env bash
# One-command updater for Owl RAG Vector Database (Linux)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${OWL_PYTHON:-python3}"

echo "🦉 Updating Owl RAG Vector Database..."
echo "Target: Python 3.12, 3.13 (docs.python.org)"
"$PYTHON" "${SCRIPT_DIR}/src/rag_scraper.py" "$@"
