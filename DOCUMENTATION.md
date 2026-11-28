# Owl Terminal AI Addon: Technical Architecture & Command Reference

**Owl** is a local, privacy-first AI terminal copilot. It watches interactive terminal commands, diagnoses errors, provides code optimizations, alerts on deprecated standard library features, and answers programming questions through an asynchronous sidecar window.

---

## 1. System Architecture

Owl is built on a non-intrusive, zero-network-leakage architecture:

```mermaid
flowchart TD
    subgraph Host Shell [Terminal Session: PowerShell / Bash / Zsh]
        Cmd["User Command\n(e.g. python -c 'import cgi')"] --> Hook["Shell Hook\n(owl_hook.ps1 / owl_hook.sh)"]
        Hook --> Log["Transcript Buffer\n(output.log / events.jsonl)"]
    end

    subgraph IPC & Sidecar Engine [Background Subprocess]
        Log --> Sidecar["Owl Sidecar GUI\n(src/sidecar.py)"]
        Sidecar --> Memory["Session Memory\n(src/ai_assistant.py)"]
    end

    subgraph Intelligence Core [Local Intelligence Pipeline]
        Memory --> Guard["Guardrails & Courtesy Engine\n(src/guardrails.py)"]
        Guard --> Runtime["Runtime Python Version Detector\n(Active virtualenv inspection)"]
        Runtime --> RAG["Local Vector Database & RAG\n(src/rag_engine.py / python_rag.db)"]
        RAG --> Dual["Dual-Backend Model Router\n(LM Studio :1234 / Ollama :11434)"]
        Dual --> Streaming["Real-Time Token Streamer\n(Reasoning filter & brevity enforcer)"]
    end

    Streaming --> Display["Dark Terminal GUI\n(Faded watermark, copy button, send icon)"]
```

### Architectural Principles
1. **Zero External Data Exfiltration**: Bypasses any corporate or system HTTP proxies via `ProxyHandler({})`. Traffic routes strictly to `127.0.0.1`.
2. **Asynchronous Non-Blocking Execution**: The shell runs completely natively. If the AI assistant is thinking or offline, your terminal is never blocked or delayed.
3. **Ephemeral Session Isolation**: Every Owl session creates a dedicated temporary directory (`%TEMP%\owl\...` on Windows, `/tmp/owl...` on Linux) containing the command FIFO/log. On exit, all logs and pipes are cleanly destroyed.

---

## 2. Cross-Platform Command Reference

Owl provides complete command parity between Windows PowerShell and Linux/macOS Bash/Zsh.

### 2.1 Core Commands

| Action | Windows PowerShell | Linux / macOS (Bash / Zsh) | Description |
| :--- | :--- | :--- | :--- |
| **Start Owl** | `owl` *(or `. .\start-owl.ps1`)* | `owl` | Opens the Owl sidecar window and starts watching the current terminal. |
| **Stop Owl** | `owl stop` *(or `exit`)* | `owl stop` *(or `exit`)* | Gracefully terminates the sidecar GUI and detaches the shell prompt hook. |
| **Update RAG Database** | `owl update-db` | `owl update-db` | Scrapes latest Python release documentation and re-indexes `data/python_rag.db`. |
| **Sync RAG (Alias)** | `owl sync-rag` | `owl sync-rag` | Identical to `owl update-db`. |
| **Direct Setup Script** | `.\setup.ps1` | `./setup.sh` | One-click hardware-aware installer and self-diagnostic suite. |
| **Direct RAG Updater** | `.\update-rag.ps1` | `./update-rag.sh` | Standalone script to update the vector database without opening Owl. |
| **Build & Packaging** | `python build.py` | `python3 build.py` | Runs tests, verifies vector DB, and packages release archives into `dist/`. |

---

## 3. Subsystem Deep-Dive

### 3.1 Local Vector Database & Hybrid RAG Engine (`src/rag_engine.py`)
Owl includes an embedded SQLite vector store (`LocalVectorDB`) with native cosine similarity. It requires zero external C++ vector libraries (such as Faiss or ChromaDB), ensuring 100% portability across operating systems.

#### Database Schema (`chunks` table)
```sql
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    version TEXT NOT NULL,
    topic TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    url TEXT NOT NULL,
    embedding BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_version ON chunks(version);
CREATE INDEX IF NOT EXISTS idx_topic ON chunks(topic);
```

#### Hybrid Retrieval Logic
Pure dense embedding search can occasionally favor generic text over specific module keywords. Owl uses a two-tier **Hybrid Retrieval** algorithm:
1. **Dense Semantic Cosine Similarity**: Computes similarity using 768-dimensional float vectors from the local embedding model (`text-embedding-nomic-embed-text-v1.5`).
2. **Lexical Keyword Boosting**: Extracts key technical identifiers from the query (e.g. `cgi`, `distutils`, `f-strings`, `type`, `gil`, `jit`). If a chunk's title or content matches an exact keyword, a `+0.30` relevance boost is applied.
3. This guarantees that deprecated modules (such as `cgi` in PEP 594) are ranked #1 when imported.

---

### 3.2 Dynamic Runtime Python Version Awareness (`src/ai_assistant.py`)
To prevent conflicts between your machine's installed Python version and modern Python documentation:
1. **Dynamic Detection**: Before constructing the prompt, `get_active_python_version()` checks the active working directory's virtual environment (`.venv/Scripts/python.exe` or `.venv/bin/python`) or the system `PATH`.
2. **Contextual Instruction**: The system prompt injects:
   ```text
   [ACTIVE ENVIRONMENT]
   Active Python Interpreter: Python 3.11
   
   [VERSION-AWARE INSTRUCTION]
   The user is running Python 3.11. Tailor your advice specifically to Python 3.11:
   - If a feature (e.g. cgi) works on 3.11 but was removed in 3.13:
     Note that it works on their current version, but warn about future removal per PEP 594 and give modern replacements.
   - If a feature requires Python 3.12+ (e.g. PEP 695) and they are on 3.10:
     Explain that their version lacks this syntax and provide the backward-compatible code.
   ```

---

### 3.3 Guardrails & Courtesy Filter (`src/guardrails.py`)
Owl acts strictly as a programming copilot and terminal agent.

* **Allowed Queries**: Error diagnostics, syntax help, terminal commands, library usage, architecture, and system administration.
* **Polite Human Courtesy**: Recognizes friendly greetings (`hi`, `hello`, `thanks`, `who are you`) and returns an immediate polite response without triggering cold robotic refusals.
* **Blocked Queries**: Automatically intercepts requests for creative stories, poems, romance, personal roleplay, and political commentary, returning:
  > *"I am configured strictly as a terminal copilot and code assistant. I can only assist with terminal commands, system administration, and programming questions."*

---

### 3.4 Dual-Backend Model Router, Llama & Custom Model Support (`src/ai_assistant.py`)
Owl automatically detects and routes to whatever local inference engine is available:

1. **LM Studio (`127.0.0.1:1234`)**: OpenAI-compatible SSE streaming endpoint `/v1/chat/completions`.
2. **Ollama (`127.0.0.1:11434`)**: Direct REST endpoint `/api/chat` with CLI fallback.
3. **Llama Models**: Built-in recommendations across all tiers include Meta's flagship and coding models:
   - `llama3.2:1b` (Ultra-light, embedded/low-power)
   - `llama3.2:3b` (Fast, lightweight instruction follower)
   - `llama3.1:8b` (Meta flagship 8B with state-of-the-art coding and reasoning)
   - `codellama:7b` & `codellama:13b` (Dedicated code synthesis models)
4. **How Custom Models Work**:
   - Owl supports any arbitrary local or network-hosted model identifier.
   - **Ollama Tags**: Pass any tag in Ollama library (e.g. `llama3.3:70b`, `deepseek-r1:8b`, `mistral`, `phi4`).
   - **LM Studio Model ID**: Pass the exact identifier of the model loaded in LM Studio Local Server.
   - **Custom Modelfiles**: Any fine-tuned or quantized GGUF registered with `ollama create <name> -f Modelfile`.
   - **Zero-Vulnerability Download**: If no AI runner is installed, setup securely downloads Ollama from official verified sources (`https://ollama.com`) and pulls the user-selected model automatically.
5. **Chain-of-Thought / Reasoning Filter**:
   - Modern reasoning models (e.g. DeepSeek-R1, Qwen reasoning) emit internal scratchpad thoughts in `delta["reasoning_content"]` or `<think>...</think>` tags.
   - Owl **strictly discards** `reasoning_content` and filters inline `<think>` tags in real-time, delivering only the crisp, final answer to the user.

---

### 3.5 Terminal UI & Visual Aesthetics (`src/sidecar.py`)
- **Seamless Dark Background**: The entire window, canvas, and input bar use a uniform `#000000` dark palette.
- **Dual-Stage Owl Watermark**:
  - *Idle Screen*: Displays the full ASCII Owl with the `READY` indicator.
  - *Active Writing*: The owl smoothly fades into a low-contrast dark watermark (`alpha: 0.30`, brightness: 0.45), allowing text on top to be 100% legible without clashing.
- **Interactive Features**:
  - `  ✓` completion mark signals stream termination.
  - One-click `📋 Copy` button below every AI response copies clean text to the clipboard and flashes `✓ Copied!`.
  - Send arrow (`➤`) on the input bar for easy mouse interaction.

---

## 4. Environment Variables & Configuration

Configuration is stored in `%APPDATA%\owl\config.json` on Windows and `~/.config/owl/config.json` on Linux. You can override settings via environment variables:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `OWL_MODEL` | Auto-detected | Force a specific local model name (e.g. `qwen2.5-coder:7b`). |
| `OWL_LMSTUDIO_HOST` | `127.0.0.1` | Hostname for local LM Studio instance. |
| `OWL_LMSTUDIO_PORT` | `1234` | Port for local LM Studio instance. |
| `OWL_OLLAMA_HOST` | `127.0.0.1` | Hostname for local Ollama instance. |
| `OWL_OLLAMA_PORT` | `11434` | Port for local Ollama instance. |
| `OWL_EMBED_URL` | `http://127.0.0.1:1234/v1/embeddings` | Local embedding endpoint for RAG vectorization. |
| `OWL_PYTHON` | Active Python path | Python interpreter used to run Owl sidecar. |

---

## 5. Troubleshooting

### 1. "Owl window failed to open"
- Ensure Tkinter is installed on your system.
  - On Linux: `sudo apt-get install python3-tk`
  - On Windows: Re-run the Python installer and ensure **tcl/tk and IDLE** is checked.
- Check the error log located at `$env:TEMP\owl.<session>\sidecar.err` (Windows) or `/tmp/owl.<session>/sidecar.err` (Linux).

### 2. "Could not reach the model"
- Ensure either LM Studio is running on port `1234` with a model loaded, or Ollama is running (`ollama serve`).
- Verify connectivity: `curl http://127.0.0.1:1234/v1/models` or `curl http://127.0.0.1:11434/api/tags`.

### 3. Deprecated Module Not Flagged
- Run `owl update-db` to ensure your local RAG vector store contains the latest PEP 594 chunks.

### 4. Updating Owl via Git Without Merge Conflicts
- To update Owl from GitHub without merge conflicts:
  ```bash
  owl update
  ```
  Or manually:
  ```bash
  git pull --rebase origin main
  ```
- **Why Conflicts Don't Occur**:
  - Owl's active mutable RAG database and session caches are stored exclusively in your user application directory (`%LOCALAPPDATA%\owl\rag` on Windows, `~/.local/share/owl/rag` on Linux).
  - The repository's `data/python_rag.db` is strictly treated as a read-only seed template, ensuring the git working directory is never dirtied by runtime operations.
