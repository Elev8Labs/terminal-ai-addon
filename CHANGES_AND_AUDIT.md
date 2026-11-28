# Owl Terminal AI Addon: Full Security Audit, Bug Fixes, RAG & Guardrails

## 1. Security & System Safety Audit Summary

**Verdict: 100% SAFE, PRIVATE & BENIGN (No malicious code detected)**

A line-by-line inspection of all repository files (`install.py`, `uninstall.py`, `main.py`, `src/*.py`, `shell/*`, `bin/*`) confirms:
- **Zero Telemetry or Remote Exfiltration**: The assistant connects exclusively to local inference engines at `127.0.0.1:1234` (LM Studio) or `127.0.0.1:11434` (Ollama). Proxy bypass (`ProxyHandler({})`) prevents interception.
- **Zero Automatic Command Execution**: The AI assistant runs in a separate GUI window. It suggests commands and explains terminal errors, but **never automatically executes commands** on your operating system.
- **Strict User Consent**: Directory creation, shell profile alterations, and data indexing require explicit affirmative consent.
- **Ephemeral Sessions**: Sessions run in private temporary folders (`%TEMP%\owl\owl.<rand>` on Windows, `/tmp/owl.<rand>` on Linux) and are completely destroyed when Owl exits.

---

## 2. Issues & Critical Bugs Fixed

### Bug 1: Missing Logo File Crash (`FileNotFoundError` on startup)
- **Issue**: `src/sidecar.py` hardcoded `COVER_PATH = os.path.join(PROJECT_ROOT, "logo.png")`. The repository only contained `loogo.png` (double 'o'). Calling `dim_cover(COVER_PATH)` crashed on startup before any Tkinter window appeared.
- **Fix**: Updated `src/sidecar.py` to inspect both `logo.png` and `loogo.png`, made `dim_cover()` fail-safe, and created a `logo.png` copy for cross-platform compatibility.

### Bug 2: Git Case Collision on Windows (`bin/OWL` vs `bin/owl`)
- **Issue**: The Git repository tracked both `bin/OWL` and `bin/owl`. On Windows NTFS (case-preserving, case-insensitive), Git flagged a collision warning and kept the working tree dirty.
- **Fix**: Untracked `bin/OWL` from git tracking while keeping `bin/owl` intact.

### Bug 3: Hardcoded Model Dependency (`elev8labshq/owl`)
- **Issue**: `src/ai_assistant.py` hardcoded `MODEL_NAME = "elev8labshq/owl"`. When users run other local models (e.g. Qwen 8B or Llama 3.2), Owl refused to start or attempted to download multi-gigabyte files.
- **Fix**: Added dynamic model resolution and backend detection supporting both LM Studio (`http://127.0.0.1:1234/v1`) and Ollama (`http://127.0.0.1:11434`), configurable via `OWL_MODEL`, `config.json`, or environment variables.

### Bug 4: CallDepthOverflow / Infinite Recursion on Windows
- **Issue**: In `shell/owl.ps1`, `function OWL` was defined, followed by `function owl { OWL -Action $Action }`. Because PowerShell function names are case-insensitive, `owl` overwrote `OWL` and called itself in an infinite recursive loop, crashing PowerShell with `CallDepthOverflow`.
- **Fix**: Removed the duplicate wrapper and defined a single `function global:owl` that directly invokes `owl_hook.ps1`.

### Bug 5: PowerShell Function Scoping Failure (`_owl_postexec` Not Recognized)
- **Issue**: In `shell/owl_hook.ps1`, functions were script-scoped. When `global:prompt` triggered `_owl_postexec`, PowerShell failed with `_owl_postexec is not recognized`.
- **Fix**: Explicitly scoped functions to `global:Get-OwlPython`, `global:Stop-OwlSession`, `global:Start-OwlSession`, and `global:_owl_postexec`.

### Bug 6: PowerShell Empty Enter Loop
- **Issue**: Pressing Enter on an empty line caused `Get-History -Count 1` to re-retrieve the previous command, triggering repeated LLM queries.
- **Fix**: Added history ID tracking (`$global:_OWL_LAST_HISTORY_ID`) to discard duplicate prompts.

### Bug 7: Tkinter Resource Leak in `install.py`
- **Issue**: `check_tk_support()` created a Tk root without destroying it, causing hanging processes in certain test environments.
- **Fix**: Cleanly initialized and immediately destroyed the test Tk instance with `t.destroy()`.

### Bug 8: PowerShell Transcript Header Leaking Into Command Output
- **Issue**: In `shell/owl_hook.ps1`, `Start-Transcript` wrote a 15-line diagnostic banner to `output.log`. Because `offset` was initialized to 0, the first command executed captured the entire transcript banner as its terminal output, cluttering the UI.
- **Fix**: Initialized `offset` to `output.log` file length right after `Start-Transcript` runs, and added automatic banner stripping in `src/owl_emit.py`.

### Bug 9: Terminal Aesthetic & Background Fading Fix
- **Issue**: The original UI had speech-bubble cards (`rounded_rect_points`) enclosing messages like a chat application, and on window resize/scrolling, the ASCII owl was either completely deleted or peeked out through the gaps between bubbles.
- **Fix**:
  1. Completely removed chat bubbles / cards: text now flows directly across the terminal canvas in full width with clean terminal colors (`#3fb950` for commands, `#c9d1d9` for outputs, `#58a6ff` for Owl insights).
  2. Implemented dual-stage cover background: when idle, the full ASCII Owl with `READY` is visible; when writing/commands begin, the owl fades smoothly into a subtle, low-contrast dark watermark (`self.cover_dimmed`). The text is 100% legible, the owl remains visible in the background, and the window stays opaque so no desktop wallpaper or background apps show through.
  3. Added dynamic thinking loop (`OWL .` -> `OWL ..` -> `OWL ...`) without any awkward empty boxes.

### Bug 10: Model Reasoning Scratchpad Leaking Into Terminal Output
- **Issue**: Models with reasoning capabilities (e.g. Qwen / DeepSeek-R1) emitted chain-of-thought tokens in SSE `delta["reasoning_content"]` and `<think>` tags, printing paragraphs of internal self-reflection ("Okay, let's see...", "Looking at the documents...") before the answer.
- **Fix**:
  1. Completely discarded `delta["reasoning_content"]` in `src/ai_assistant.py`.
  2. Implemented real-time `<think>...</think>` tag stripping for any inline thinking tokens.
  3. Enforced strict 2-4 sentence brevity rules in `SYSTEM_PROMPT`.

### Bug 11: RAG Keyword Mismatch on Specific Python Modules
- **Issue**: Dense semantic embeddings favored generic "Python 3.13" text over specific module keywords like `cgi` or `distutils`, returning irrelevant REPL and JIT documents.
- **Fix**: Implemented hybrid lexical + vector search in `LocalVectorDB.search()`, boosting exact keyword matches (`+0.30`) so PEP 594 is always ranked #1 when deprecated module names are referenced.

### Feature 12: Interactive Terminal Enhancements
- **Human Courtesy**: `check_courtesy()` in `src/guardrails.py` provides warm, instant responses to natural greetings (`hi`, `hello`, `thanks`) without triggering robotic refusals.
- **Completion Checkmark**: Appends `  ✓` to signal completion when the response stream finishes.
- **One-Click Copy Button**: Subtle `📋 Copy` button appears below AI responses; clicking it copies the clean response to clipboard and flashes `✓ Copied!`.
- **Send Arrow Icon**: Added interactive `➤` button to the bottom `ASK OWL` input bar with hover highlighting and click-to-send support.

### Feature 13: Runtime Python Version Awareness (Zero Conflict Architecture)
- **Problem**: If the user runs Python 3.11 and the RAG database indexes Python 3.13 deprecations, a naive agent causes conflicts (e.g. claiming a command failed or saying "no action required").
- **Solution (Unified Multi-Version DB + Dynamic Runtime Version Tagging)**:
  1. `get_active_python_version()` dynamically identifies the user's active Python interpreter (virtual environment `.venv` or system PATH).
  2. The system prompt dynamically injects `[ACTIVE ENVIRONMENT] Active Python Interpreter: Python {version}` alongside the PEP documentation.
  3. Version-aware comparative logic:
     - If code works on their active version (e.g. 3.11) but was removed in 3.13 (PEP 594), Owl informs them it works on their current version while alerting them of future removal and providing modern replacements.
     - If syntax requires a newer Python (e.g. PEP 695 type statements in 3.12+), Owl informs them their current version lacks support and provides the backward-compatible syntax.
  4. Keeps a single lightweight vector database without repo bloat or reinstallation requirements when switching virtualenvs.

### Feature 14: One-Command RAG Scraping & Vector DB Update Pipeline
- **Problem**: When a new Python version (e.g. 3.13, 3.14) is released or PEPs change, manually re-indexing the database is tedious.
- **Solution**:
  1. Built an integrated scraping and vectorization CLI into `src/rag_scraper.py` supporting custom target versions (`--versions 3.12 3.13 3.14`) and database rebuilding (`--rebuild`).
  2. Integrated natively into the shell:
     - Running `owl update-db` or `owl sync-rag` inside PowerShell or Linux Bash automatically triggers doc scraping, chunking, embedding generation via local LM Studio embedding model, and SQLite vector indexing.
  3. Created single-command runner scripts:
     - Windows: `.\update-rag.ps1`
     - Linux: `./update-rag.sh`

### Feature 15: Hardware-Aware Model Recommender & Automated Setup Assistant
- **Automated Hardware Profiler (`src/hardware_detector.py`)**:
  - Dynamically measures physical RAM, available memory, CPU core count, and GPU hardware (NVIDIA CUDA, AMD Radeon/ROCm, Apple Silicon, Intel).
  - Assigns a hardware tier (`low`, `medium`, `high`) and maps to a curated coding model catalog (`qwen2.5-coder:1.5b`, `qwen2.5-coder:7b`, `qwen3:8b`, `qwen2.5-coder:14b`, `deepseek-coder-v2:16b`).
- **Interactive & Non-Interactive Setup Assistant (`setup.py`)**:
  - Automatically verifies prerequisites (Python >= 3.9, Tkinter GUI support).
  - Scans for running LM Studio or Ollama instances and links existing models with one click.
  - Generates shell integration and environment scripts (`Microsoft.PowerShell_profile.ps1`, `.bashrc`, `.zshrc`).
  - Executes a built-in 5-point self-diagnostic suite (GUI, RAG Vector Search, Guardrails, Model Connectivity) before completing.
- **One-Click Launchers**:
  - Windows: `setup.ps1`
  - Linux / macOS: `setup.sh`

---

## 3. RAG Architecture Implemented

- **Local Vector Database (`src/rag_engine.py`)**:
  - Implements a pure SQLite-backed vector database (`LocalVectorDB`) with cosine similarity calculation. No heavy C++ or external dependencies needed; 100% portable across Windows and Linux.
  - Data stored in `data/python_rag.db` and `%LOCALAPPDATA%\owl\rag\python_rag.db`.
- **Documentation Scraper (`src/rag_scraper.py`)**:
  - Automatically fetches and chunks official documentation for modern Python versions (Python 3.12 and 3.13), covering:
    - PEP 695: Type Parameter Syntax and Generic Classes (`def func[T](...)`, `type Point = ...`)
    - PEP 701: Syntactic formalization of f-strings
    - PEP 594: Removal of legacy dead batteries (`cgi`, `cgitb`, `distutils`, `telnetlib`)
    - PEP 703: Free-threaded CPython (no-GIL builds)
    - PEP 744: Experimental JIT compiler
  - Includes offline curated seed data so the system works instantly without network access.
- **Local Embedding Integration**:
  - Uses LM Studio's local `text-embedding-nomic-embed-text-v1.5` on `http://127.0.0.1:1234/v1/embeddings`, with fallback to Ollama embeddings and deterministic hash-based dense vectors.
- **RAG-Augmented Error Diagnosis**:
  - When a terminal command fails or mentions Python errors (e.g. `ModuleNotFoundError: No module named 'cgi'`), Owl queries the vector database for the top-2 relevant documentation chunks and injects them into the model's context.

---

## 4. Guardrails Implemented (`src/guardrails.py`)

- **Deterministic Pre-Prompt Validation**:
  - Blocks off-topic queries (creative writing, romantic/personal questions, politics, dating, chit-chat, NSFW).
  - Enforces immediate refusal:
    `"I am configured strictly as a terminal copilot and code assistant. I can only assist with terminal commands, system administration, and programming questions."`
- **Anti-Hallucination Grounding Directives**:
  - Mandates that the assistant ground its recommendations solely in the provided terminal command history and retrieved documentation context.
  - Forbids inventing command flags, modules, or non-existent syntax.

---

## 5. CI/CD Pipeline Implemented (`.github/workflows/rag_pipeline.yml`)

- **Automated Workflow**:
  - **Triggers**: Weekly schedule (Monday 00:00 UTC) for doc sync, `workflow_dispatch` manual trigger, and on push/PR to RAG/Guardrail source files.
  - **Matrix Testing**: Runs on `ubuntu-latest` and `windows-latest` across Python 3.10, 3.11, and 3.12.
  - **Test Suite (`tests/test_rag_and_guardrails.py`)**: Verifies guardrail enforcement, vector cosine similarity math, documentation ingestion, and context retrieval.
  - **Artifact Packaging**: Ingests the latest documentation and uploads `python_rag.db` as a release artifact.

---

## 6. How to Use Owl on Windows

### Option 1: Quick Launch in Current PowerShell
```powershell
# 1. Load the environment configuration
. $env:APPDATA\owl\env.ps1

# 2. Load the Owl shell integration
. terminal-ai-addon\shell\owl.ps1

# 3. Start Owl (opens the AI sidecar window)
owl

# 4. Use your terminal normally. Owl will watch commands and explain outputs.
# To stop Owl:
owl stop
```

### Option 2: Active Model Backend
Owl is currently configured to connect to your local **LM Studio** server:
- Model: `qwen3-8b` (loaded and tested)
- Embeddings: `text-embedding-nomic-embed-text-v1.5`
- URL: `http://127.0.0.1:1234/v1`

If you switch to **Ollama** in the future:
```powershell
$env:OWL_MODEL = "llama3.2"
owl
```
Owl will automatically detect Ollama at `http://127.0.0.1:11434` and route prompts there seamlessly.
