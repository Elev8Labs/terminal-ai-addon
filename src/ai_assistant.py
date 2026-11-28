import json
import os
import shutil
import subprocess as sp
import sys
import time
import urllib.error
import urllib.request

from consent import allowed
from guardrails import check_courtesy, format_guardrail_prompt, validate_input
from paths import is_windows, load_config
from rag_engine import RAGRetriever

DEFAULT_MODEL = "qwen2.5-coder:7b"
MAX_MODEL_OUTPUT = 4000
MAX_ACTIONS_IN_PROMPT = 40
MAX_CHAT_MESSAGES = 30

_version_cache = {}


def get_active_python_version(cwd: str = "") -> str:
    """Detects active Python version from virtualenv in cwd or system path."""
    if cwd and cwd in _version_cache:
        return _version_cache[cwd]
    
    flags = sp.CREATE_NO_WINDOW if is_windows() else 0

    # 1. Check local virtualenv in cwd (e.g. .venv)
    if cwd:
        for venv_sub in (".venv", "venv", "env"):
            p = os.path.join(cwd, venv_sub, "Scripts" if is_windows() else "bin", "python.exe" if is_windows() else "python")
            if os.path.isfile(p):
                try:
                    out = sp.check_output([p, "-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"], text=True, timeout=2, creationflags=flags).strip()
                    if out:
                        _version_cache[cwd] = out
                        return out
                except Exception:
                    pass

    # 2. For active system python, use the running interpreter directly (zero process popups)
    active_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
    if cwd:
        _version_cache[cwd] = active_ver
    return active_ver

LMSTUDIO_HOST = os.environ.get("OWL_LMSTUDIO_HOST", "127.0.0.1")
LMSTUDIO_PORT = int(os.environ.get("OWL_LMSTUDIO_PORT", 1234))
LMSTUDIO_URL = f"http://{LMSTUDIO_HOST}:{LMSTUDIO_PORT}/v1/chat/completions"

OLLAMA_HOST = os.environ.get("OWL_OLLAMA_HOST", "127.0.0.1")
OLLAMA_PORT = int(os.environ.get("OWL_OLLAMA_PORT", 11434))
OLLAMA_CHAT_URL = f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/api/chat"

_rag_retriever = None


def get_rag_retriever():
    global _rag_retriever
    if _rag_retriever is None:
        _rag_retriever = RAGRetriever()
    return _rag_retriever


def _local_opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def find_ollama() -> str:
    """Finds the Ollama executable on the system and ensures its directory is in PATH."""
    found = shutil.which("ollama")
    if found:
        return found
    if is_windows():
        candidates = [
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"),
            r"C:\Program Files\Ollama\ollama.exe",
        ]
        for c in candidates:
            if os.path.isfile(c):
                d = os.path.dirname(c)
                if d not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
                return c
    else:
        for c in ("/usr/local/bin/ollama", "/usr/bin/ollama", os.path.expanduser("~/.local/bin/ollama")):
            if os.path.isfile(c):
                d = os.path.dirname(c)
                if d not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
                return c
    return ""


def ensure_ollama_daemon() -> bool:
    """If Ollama is installed but its background service on port 11434 is not running, auto-start it."""
    # Check if already active
    try:
        req = urllib.request.Request(f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/api/version")
        with _local_opener().open(req, timeout=1.0) as resp:
            if resp.status == 200:
                return True
    except Exception:
        pass

    ollama_bin = find_ollama()
    if not ollama_bin:
        return False

    try:
        flags = sp.CREATE_NO_WINDOW if is_windows() else 0
        sp.Popen(
            [ollama_bin, "serve"],
            creationflags=flags,
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
        )
        for _ in range(8):
            time.sleep(0.5)
            try:
                req = urllib.request.Request(f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/api/version")
                with _local_opener().open(req, timeout=1.0) as resp:
                    if resp.status == 200:
                        return True
            except Exception:
                pass
    except Exception:
        pass
    return False


def match_model(target: str, available: list) -> str:
    """Intelligently matches a requested model against available local models,
    handling colons, hyphens, prefixes, tags, and falling back safely.
    """
    if not available:
        return target or DEFAULT_MODEL
    if not target:
        return available[0]

    # 1. Exact match
    if target in available:
        return target

    # 2. Normalized match (colons vs hyphens vs case)
    target_norm = target.lower().replace("-", ":")
    for m in available:
        if m.lower().replace("-", ":") == target_norm:
            return m

    # 3. Base name match (e.g., 'qwen3' matching 'qwen3:8b' or 'qwen3:latest')
    target_base = target.split(":")[0].split("-")[0].lower()
    for m in available:
        m_base = m.split(":")[0].split("-")[0].lower()
        if target_base == m_base:
            return m

    # 4. Substring match
    for m in available:
        if target_norm in m.lower() or m.lower() in target_norm:
            return m

    # 5. Prioritize common coding models if present
    for preferred in ("qwen", "llama", "deepseek", "codellama"):
        for m in available:
            if preferred in m.lower():
                return m

    # 6. Fallback: use first available installed model so Owl actually functions
    return available[0]


def find_lms() -> str:
    """Finds LM Studio's `lms` CLI executable if installed."""
    found = shutil.which("lms")
    if found:
        return found
    if is_windows():
        candidates = [
            os.path.expanduser(r"~\.lmstudio\bin\lms.exe"),
            os.path.expandvars(r"%USERPROFILE%\.lmstudio\bin\lms.exe"),
        ]
    else:
        candidates = [
            os.path.expanduser("~/.lmstudio/bin/lms"),
            "/usr/local/bin/lms",
        ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return ""


def _auto_load_lmstudio_model(model_id: str) -> bool:
    """Attempts to auto-load a model in LM Studio via `lms load <model_id> -y`."""
    lms_bin = find_lms()
    if not lms_bin or not model_id:
        return False
    try:
        flags = sp.CREATE_NO_WINDOW if is_windows() else 0
        res = sp.run(
            [lms_bin, "load", model_id, "-y"],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=flags,
        )
        return res.returncode == 0
    except Exception:
        return False


def _get_lmstudio_models(configured_model: str = "", auto_load: bool = False):
    """Returns (is_running, list_of_model_ids) from LM Studio.
    If auto_load=True and LM Studio is not running or has no loaded model,
    attempts to start the server and load the matching downloaded model via `lms`.
    """
    def _query():
        req = urllib.request.Request(f"http://{LMSTUDIO_HOST}:{LMSTUDIO_PORT}/v1/models")
        with _local_opener().open(req, timeout=1.2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            loaded = [m.get("id") for m in data.get("data", []) if m.get("id")]
            if loaded:
                return True, loaded, True
            # LM Studio 0.3+ lists downloaded (unloaded) models under /api/v0/models
            try:
                req_v0 = urllib.request.Request(f"http://{LMSTUDIO_HOST}:{LMSTUDIO_PORT}/api/v0/models")
                with _local_opener().open(req_v0, timeout=1.2) as resp_v0:
                    data_v0 = json.loads(resp_v0.read().decode("utf-8"))
                    v0_list = data_v0.get("data", []) if isinstance(data_v0, dict) else data_v0
                    models_v0 = [
                        m.get("id") for m in v0_list
                        if isinstance(m, dict) and m.get("id") and m.get("type") != "embeddings"
                    ]
                    if models_v0:
                        return True, models_v0, False
            except Exception:
                pass
            return True, [], False

    try:
        running, models, is_loaded = _query()
        if auto_load and running and models and not is_loaded:
            target = match_model(configured_model, models)
            _auto_load_lmstudio_model(target)
        return running, models
    except Exception:
        if auto_load:
            lms_bin = find_lms()
            if lms_bin:
                try:
                    flags = sp.CREATE_NO_WINDOW if is_windows() else 0
                    sp.run([lms_bin, "server", "start", "--port", str(LMSTUDIO_PORT)], capture_output=True, timeout=10, creationflags=flags)
                    for _ in range(4):
                        time.sleep(0.75)
                        try:
                            running, models, is_loaded = _query()
                            if running:
                                if not models:
                                    # Fallback: list downloaded models via `lms ls --json`
                                    ls_out = sp.run([lms_bin, "ls", "--json"], capture_output=True, text=True, timeout=5, creationflags=flags).stdout
                                    if ls_out.strip():
                                        ls_data = json.loads(ls_out)
                                        models = [m.get("modelKey") or m.get("id") or m.get("path") for m in ls_data if isinstance(m, dict) and m.get("type") != "embedding"]
                                        models = [m for m in models if m]
                                if models and not is_loaded:
                                    target = match_model(configured_model, models)
                                    _auto_load_lmstudio_model(target)
                                return running, models
                        except Exception:
                            pass
                except Exception:
                    pass
        return False, []


def detect_backend():
    """Detects whether LM Studio or Ollama is available locally.
    Returns ('lmstudio' | 'ollama', model_name, endpoint_url)
    """
    configured_model = os.environ.get("OWL_MODEL") or load_config().get("model") or ""

    # 1. Check LM Studio (port 1234)
    lms_running, lms_models = _get_lmstudio_models(configured_model=configured_model, auto_load=False)
    if lms_running and lms_models:
        chosen = match_model(configured_model, lms_models)
        return "lmstudio", chosen, LMSTUDIO_URL

    # 2. Check Ollama (port 11434)
    try:
        req = urllib.request.Request(f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/api/tags")
        with _local_opener().open(req, timeout=1.2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name") for m in data.get("models", []) if m.get("name")]
            if models:
                chosen = match_model(configured_model, models)
                return "ollama", chosen, OLLAMA_CHAT_URL
    except Exception:
        pass

    # 3. If Ollama is installed on system, try auto-starting background daemon
    if ensure_ollama_daemon():
        try:
            req = urllib.request.Request(f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/api/tags")
            with _local_opener().open(req, timeout=1.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                if models:
                    chosen = match_model(configured_model, models)
                    return "ollama", chosen, OLLAMA_CHAT_URL
                elif configured_model:
                    return "ollama", configured_model, OLLAMA_CHAT_URL
        except Exception:
            pass

    # Fallback: if Ollama binary is present on disk, default to Ollama endpoint
    if find_ollama():
        chosen = configured_model or DEFAULT_MODEL
        return "ollama", chosen, OLLAMA_CHAT_URL

    chosen = configured_model or DEFAULT_MODEL
    return "lmstudio", chosen, LMSTUDIO_URL


def get_model_name():
    _, model, _ = detect_backend()
    return model


def ensure_model():
    """Checks that a local AI backend and model are ready, auto-starting Ollama if installed."""
    if not allowed("local_ollama"):
        return False, "Local AI backend access was not granted during install."

    backend, model, _ = detect_backend()

    # 1. LM Studio check (auto-starts server and loads model via `lms` if needed)
    lms_running, lms_models = _get_lmstudio_models(configured_model=model, auto_load=True)
    if lms_running and lms_models:
        chosen = match_model(model, lms_models)
        return True, f"LM Studio model '{chosen}' ready"

    # 2. Ollama HTTP check (with daemon auto-start)
    ollama_running = False
    try:
        req = urllib.request.Request(f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/api/tags")
        with _local_opener().open(req, timeout=1.2) as resp:
            ollama_running = True
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name") for m in data.get("models", []) if m.get("name")]
            if models:
                chosen = match_model(model, models)
                return True, f"Ollama model '{chosen}' ready"
    except Exception:
        if ensure_ollama_daemon():
            try:
                req = urllib.request.Request(f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/api/tags")
                with _local_opener().open(req, timeout=1.5) as resp:
                    ollama_running = True
                    data = json.loads(resp.read().decode("utf-8"))
                    models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                    if models:
                        chosen = match_model(model, models)
                        return True, f"Ollama model '{chosen}' ready"
            except Exception:
                pass

    # 3. Ollama CLI fallback (check even if HTTP /api/tags returned empty)
    ollama_bin = find_ollama()
    if ollama_bin:
        try:
            flags = sp.CREATE_NO_WINDOW if is_windows() else 0
            res = sp.run(
                [ollama_bin, "list"],
                capture_output=True,
                text=True,
                check=True,
                creationflags=flags,
            ).stdout
            lines = [l.split()[0] for l in res.splitlines()[1:] if l.strip()]
            if lines:
                chosen = match_model(model, lines)
                return True, f"Ollama model '{chosen}' ready"
        except Exception:
            pass

    if lms_running:
        return False, (
            f"LM Studio is running at {LMSTUDIO_HOST}:{LMSTUDIO_PORT}, but no model is loaded. "
            f"Load '{model}' in LM Studio's Local Server tab."
        )

    if ollama_running or ollama_bin:
        return False, (
            f"Ollama is running at {OLLAMA_HOST}:{OLLAMA_PORT}, but no models were found in Ollama.\n"
            f"• If using Ollama: run 'ollama pull {model}' in your terminal.\n"
            f"• If using LM Studio: start its Local Server on port {LMSTUDIO_PORT} and load '{model}'."
        )

    return False, f"Local AI model server not detected at {LMSTUDIO_HOST}:{LMSTUDIO_PORT} or {OLLAMA_HOST}:{OLLAMA_PORT}."


def _clip(text, limit):
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit] + "\n... [truncated]\n"


class SessionMemory:
    def __init__(self):
        self.actions = []
        self.messages = []

    def record_action(self, cmd, output, status, cwd):
        self.actions.append(
            {
                "cmd": cmd,
                "output": _clip(output, MAX_MODEL_OUTPUT),
                "status": status,
                "cwd": cwd,
            }
        )

    def action_digest(self):
        if not self.actions:
            return "No terminal commands have been recorded yet."

        lines = []
        start = max(0, len(self.actions) - MAX_ACTIONS_IN_PROMPT)
        for index, action in enumerate(self.actions[start:], start=start + 1):
            lines.append(
                f"[{index}] cwd={action['cwd']}  exit={action['status']}\n"
                f"$ {action['cmd']}\n"
                f"{action['output'] or '(no output)'}"
            )
        return "\n\n".join(lines)

    def add_user(self, content):
        self.messages.append({"role": "user", "content": content})

    def add_assistant(self, content):
        self.messages.append({"role": "assistant", "content": content})

    def build_messages(self):
        # 1. Fetch relevant documentation via RAG
        rag_context = ""
        last_action = self.actions[-1] if self.actions else None
        last_user = self.messages[-1]["content"] if self.messages else ""
        cwd = last_action['cwd'] if last_action else ""
        py_ver = get_active_python_version(cwd)

        query_text = f"{last_user}\n{last_action['cmd'] if last_action else ''}\n{last_action['output'] if last_action else ''}"
        retriever = get_rag_retriever()
        if retriever.is_python_relevant(query_text):
            rag_context = retriever.retrieve_context(query_text, top_k=2)

        # 2. Build system prompt enriched with guardrails, active version, and RAG context
        base_prompt = format_guardrail_prompt(SYSTEM_PROMPT)
        base_prompt += f"\n[ACTIVE ENVIRONMENT]\nActive Python Interpreter: Python {py_ver}\n"
        if rag_context:
            base_prompt += "\n" + rag_context
            base_prompt += (
                f"\n[VERSION-AWARE INSTRUCTION]\n"
                f"The user is running Python {py_ver}. Rigorously verify all code and syntax against Python {py_ver}:\n"
                f"- SYNTAX & VERSION INCOMPATIBILITIES: If a syntax feature requires Python 3.12+ (such as PEP 701 nested f-strings with reused quotes or backslashes, or PEP 695 type parameter syntax) and the user is running Python {py_ver} (< 3.12):\n"
                f"  Explicitly state that this causes a SyntaxError on Python {py_ver} (PEP 701 requires Python 3.12+) and provide the Python {py_ver}-compatible equivalent.\n"
                f"- DEPRECATED/REMOVED MODULES: If a module (cgi, distutils, pipes) is removed in Python 3.13 per PEP 594 but works on {py_ver}:\n"
                f"  Warn that it is removed in Python 3.13 and provide the modern replacement.\n"
                f"- CODE OPTIMALITY: If code is overly nested, fragile, or unoptimal, point out the flaw and provide the cleaner, idiomatic version.\n"
            )

        system = (
            base_prompt
            + "\n\nSession command history:\n"
            + self.action_digest()
        )
        recent = self.messages[-MAX_CHAT_MESSAGES:]
        return [{"role": "system", "content": system}] + recent


SYSTEM_PROMPT = """You are Owl, an ultra-precise, rigorous code reviewer and terminal copilot.

CORE DIRECTIVE:
Provide a meticulous, high-accuracy analysis of every command and code snippet. Point out ALL potential pitfalls, including:
1. ERRORS & SHELL QUIRKS:
   - Check syntax and shell escaping (e.g. in PowerShell/Bash, unescaped quotes or nested quotes cause shell ParserErrors).
   - Check language/version compatibility (e.g. features requiring Python 3.12+ like PEP 701 or PEP 695 running on older Python, or deprecated modules like cgi/pipes in Python 3.13 per PEP 594).
   - Never assume or hallucinate that a command ran cleanly if there are underlying syntax or escaping issues.
2. CODE OPTIMALITY & BEST PRACTICES:
   - Identify unoptimal, complex, or fragile patterns (e.g. list comprehensions inside join() instead of generator expressions, excessive nesting, or redundant conversions).
   - Provide the cleaner, idiomatic, high-performance alternative.
3. CONCISE STRUCTURED FORMAT:
   - State the exact status, syntax issue, shell escaping quirk, or version conflict in 1-2 sentences.
   - Explain the code optimality improvement in 1 sentence.
   - Provide the optimal, clean, corrected code snippet.
4. BREVITY: Keep the total output to 2-4 sentences max. Be sharp, authoritative, and direct. Never output thinking scratchpads or filler words.
5. COURTESY: Respond warmly in 1 short sentence to greetings (e.g. 'hi', 'thanks').
"""


def stream_chat(messages):
    if not allowed("local_ollama"):
        yield "Local AI access was not granted during install."
        return

    # Check guardrails and courtesy on latest user message
    latest_user_content = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            latest_user_content = msg.get("content", "")
            break

    # If it is a direct user chat (not automated terminal prompt)
    if latest_user_content and not latest_user_content.startswith("A command just ran in the terminal."):
        courtesy = check_courtesy(latest_user_content)
        if courtesy:
            yield courtesy
            return
        is_allowed, refusal = validate_input(latest_user_content)
        if not is_allowed:
            yield refusal
            return

    backend, model_name, endpoint_url = detect_backend()

    # Optimize for reasoning models (Qwen, DeepSeek) by suppressing slow internal thinking
    prepared_messages = []
    for idx, msg in enumerate(messages):
        m_copy = dict(msg)
        if idx == len(messages) - 1 and m_copy.get("role") == "user":
            content = m_copy.get("content", "")
            if not content.startswith("/no_think"):
                m_copy["content"] = "/no_think\n" + content
        prepared_messages.append(m_copy)

    if backend == "lmstudio":
        # LM Studio OpenAI-compatible SSE streaming
        body = json.dumps(
            {
                "model": model_name,
                "messages": prepared_messages,
                "stream": True,
                "temperature": 0.1,
                "max_tokens": 2048,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            endpoint_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            in_think = False
            content_emitted = False
            fallback_reasoning = []
            with _local_opener().open(req, timeout=300) as response:
                for raw in response:
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    payload_str = line[5:].strip()
                    if payload_str == "[DONE]":
                        break
                    try:
                        payload = json.loads(payload_str)
                    except json.JSONDecodeError:
                        continue
                    choices = payload.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta") or {}
                        # Buffer reasoning tokens as emergency fallback
                        r_chunk = delta.get("reasoning_content") or ""
                        if r_chunk:
                            fallback_reasoning.append(r_chunk)

                        chunk = delta.get("content") or ""
                        if not chunk:
                            continue

                        # Filter <think>...</think> tags if model emits them in content
                        if in_think:
                            if "</think>" in chunk:
                                in_think = False
                                chunk = chunk.split("</think>", 1)[1].lstrip()
                            else:
                                continue
                        elif "<think>" in chunk:
                            before, after = chunk.split("<think>", 1)
                            if "</think>" in after:
                                in_think = False
                                chunk = (before + after.split("</think>", 1)[1]).strip()
                            else:
                                in_think = True
                                chunk = before

                        if chunk:
                            content_emitted = True
                            yield chunk

            # Emergency fallback: if model only produced reasoning and zero content
            if not content_emitted and fallback_reasoning:
                full_r = "".join(fallback_reasoning).strip()
                # Extract the last concluding sentence(s)
                sentences = [s.strip() for s in full_r.split(".") if s.strip()]
                if sentences:
                    summary = ". ".join(sentences[-2:]) + "."
                    yield summary
            return
        except Exception as exc:
            yield f"Error connecting to LM Studio at {endpoint_url}: {exc}"
            return

    # Ollama streaming
    body = json.dumps(
        {
            "model": model_name,
            "messages": messages,
            "stream": True,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        endpoint_url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with _local_opener().open(request, timeout=300) as response:
            for raw in response:
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                message = payload.get("message") or {}
                chunk = message.get("content") or ""
                if chunk:
                    yield chunk
                if payload.get("done"):
                    break
        return
    except urllib.error.URLError:
        pass

    # Ollama CLI fallback
    try:
        ollama_bin = find_ollama() or "ollama"
        transcript = []
        for message in messages:
            role = message.get("role", "user").upper()
            transcript.append(f"{role}:\n{message.get('content', '')}")
        prompt = "\n\n".join(transcript) + "\n\nASSISTANT:\n"
        flags = sp.CREATE_NO_WINDOW if is_windows() else 0
        proc = sp.Popen(
            [ollama_bin, "run", model_name],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            text=True,
            creationflags=flags,
        )
        stdout, _ = proc.communicate(prompt)
        if stdout:
            yield stdout
    except (FileNotFoundError, sp.CalledProcessError):
        yield "Local AI model server not detected at 127.0.0.1:1234 or 127.0.0.1:11434.\nTip: Start Ollama ('ollama serve') or LM Studio (port 1234)."


if __name__ == "__main__":
    ok, message = ensure_model()
    print(f"Backend status: {message}")
    sys.exit(0 if ok else 1)
