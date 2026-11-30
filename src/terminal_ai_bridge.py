"""Security-first bridge connecting terminal-ai-addon (base) with Terminal_ai (enhancements).

Preserves terminal-ai-addon's consent gating, strict loopback isolation, and zero
arbitrary code execution while adding Terminal_ai's multi-backend routing
(LM Studio + Ollama), guardrails, RAG Python version awareness, live activity
reporting, minimal troubleshooting hints, and user-confirmation gates.
"""

import importlib.util
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess as sp
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from consent import allowed
from paths import data_dir, is_windows, load_config, project_root, save_config

DEFAULT_MODEL = "qwen2.5-coder:7b"
FALLBACK_OLLAMA_MODEL = "elev8labshq/owl"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
BACKEND_CACHE_TTL = 15.0
PROBE_TIMEOUT_SEC = 0.25
HTTP_TIMEOUT_SEC = 1.0
EMBED_TIMEOUT_SEC = 1.5

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_LOCK = threading.Lock()
_MODEL_INIT_LOCK = threading.Lock()
_backend_cache = {"ts": 0.0, "value": None}
_version_cache = {}
_addon_modules_loaded = False
_guardrails_mod = None
_rag_engine_mod = None
_rag_cache = {"path": None, "mtime": None, "chunks": None}
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\r")
_OLLAMA_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


def _resolve_addon_root():
    """Return the bundled project root, with the old sibling layout as fallback."""
    local_root = project_root()
    local_src = os.path.join(local_root, "src")
    if all(os.path.isfile(os.path.join(local_src, name)) for name in ("guardrails.py", "rag_engine.py")):
        return local_root

    # Preserve compatibility for older split checkouts. This is only used when
    # the add-on does not contain its bundled enhancement modules.
    override = os.environ.get("OWL_ADDON_DIR", "").strip()
    if override and os.path.isdir(override):
        return os.path.abspath(override)
    sibling = os.path.join(os.path.dirname(project_root()), "Terminal_ai")
    if os.path.isdir(sibling):
        return sibling
    return None


def _load_module_isolated(name, file_path):
    """Load a module from file_path without shadowing terminal-ai-addon's own src modules."""
    if not os.path.isfile(file_path):
        return None
    spec = importlib.util.spec_from_file_location(f"_owl_addon_{name}", file_path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    if _SRC_DIR not in sys.path:
        sys.path.insert(0, _SRC_DIR)
    spec.loader.exec_module(mod)
    return mod


def _ensure_addon_modules():
    """Lazily load the bundled guardrails and RAG engine."""
    global _addon_modules_loaded, _guardrails_mod, _rag_engine_mod
    if _addon_modules_loaded:
        return
    _addon_modules_loaded = True
    addon_root = _resolve_addon_root()
    if not addon_root:
        return
    addon_src = os.path.join(addon_root, "src")
    if not os.path.isdir(addon_src):
        return
    try:
        _guardrails_mod = _load_module_isolated(
            "guardrails", os.path.join(addon_src, "guardrails.py")
        )
    except Exception:
        _guardrails_mod = None
    try:
        _rag_engine_mod = _load_module_isolated(
            "rag_engine", os.path.join(addon_src, "rag_engine.py")
        )
    except Exception:
        _rag_engine_mod = None


def addon_available():
    """Return True if at least one Terminal_ai enhancement module is available."""
    _ensure_addon_modules()
    return _guardrails_mod is not None or _rag_engine_mod is not None


def addon_summary():
    """Return a concise description of active addon features."""
    _ensure_addon_modules()
    parts = []
    if _guardrails_mod is not None:
        parts.append("guardrails")
    if _rag_engine_mod is not None:
        db_path, read_only = _resolve_rag_db_path()
        if db_path:
            mode = "read-only" if read_only else "local"
            parts.append(f"RAG ({mode})")
        else:
            parts.append("RAG (no db)")
    return ", ".join(parts) if parts else "standalone base"


def format_solution(category, issue, detail=""):
    """Format an issue with the minimal actionable fix for install/processing/deletion/security."""
    py = sys.executable
    hints = {
        "install": f"Re-run: {py} install.py (or install missing OS/Python dependencies like python3-tk / Pillow).",
        "permission": f"Grant permission via: {py} install.py",
        "security": "Keep endpoints on loopback (127.0.0.1 / localhost) and verify grants in config.json.",
        "processing": "Start Ollama ('ollama serve') or LM Studio on 127.0.0.1:1234 with a loaded model.",
        "deletion": f"Close active terminals/Owl first, then run: {py} uninstall.py (or 'owl stop').",
    }
    fix = detail.strip() or hints.get(category, hints["processing"])
    return f"{issue}\nMinimal fix: {fix}"


def _safe_host(raw_host, default="127.0.0.1"):
    host = (raw_host or "").strip()
    if host in LOOPBACK_HOSTS:
        return host
    return default


def _safe_port(raw_port, default):
    try:
        port = int(raw_port)
        if 1 <= port <= 65535:
            return port
    except (TypeError, ValueError):
        pass
    return default


def _is_loopback_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        return parsed.scheme in {"http", "https"} and (parsed.hostname or "") in LOOPBACK_HOSTS
    except Exception:
        return False


def _endpoints():
    lms_host = _safe_host(os.environ.get("OWL_LMSTUDIO_HOST"), "127.0.0.1")
    lms_port = _safe_port(os.environ.get("OWL_LMSTUDIO_PORT"), 1234)
    oll_host = _safe_host(os.environ.get("OWL_OLLAMA_HOST"), "127.0.0.1")
    oll_port = _safe_port(os.environ.get("OWL_OLLAMA_PORT"), 11434)
    return {
        "lms_host": lms_host,
        "lms_port": lms_port,
        "lms_base": f"http://{lms_host}:{lms_port}",
        "lms_chat": f"http://{lms_host}:{lms_port}/v1/chat/completions",
        "oll_host": oll_host,
        "oll_port": oll_port,
        "oll_base": f"http://{oll_host}:{oll_port}",
        "oll_chat": f"http://{oll_host}:{oll_port}/api/chat",
    }


def _local_opener():
    # Ignore HTTP(S)_PROXY so terminal history cannot leave this machine.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _port_open(host, port, timeout=PROBE_TIMEOUT_SEC):
    """Fast TCP probe to avoid multi-second HTTP timeouts when a local server is down."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _http_get_json(url, timeout=HTTP_TIMEOUT_SEC):
    if not _is_loopback_url(url):
        return None
    req = urllib.request.Request(url)
    with _local_opener().open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_active_python_version(cwd=""):
    """Safely detect Python version without executing untrusted binaries in cwd."""
    if cwd and cwd in _version_cache:
        return _version_cache[cwd]

    if cwd:
        for venv_sub in (".venv", "venv", "env"):
            cfg = os.path.join(cwd, venv_sub, "pyvenv.cfg")
            if os.path.isfile(cfg):
                try:
                    with open(cfg, "r", encoding="utf-8", errors="replace") as handle:
                        for line in handle:
                            m = re.match(
                                r"^\s*(?:version|version_info)\s*=\s*(\d+\.\d+)",
                                line,
                            )
                            if m:
                                ver = m.group(1)
                                _version_cache[cwd] = ver
                                return ver
                except OSError:
                    pass

    active_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
    if cwd:
        _version_cache[cwd] = active_ver
    return active_ver


def find_ollama():
    found = shutil.which("ollama")
    if found:
        return found
    if is_windows():
        candidates = [
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"),
            r"C:\Program Files\Ollama\ollama.exe",
        ]
    else:
        candidates = [
            "/usr/local/bin/ollama",
            "/usr/bin/ollama",
            os.path.expanduser("~/.local/bin/ollama"),
        ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return ""


def find_lms():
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
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return ""


def _user_ollama_manifests():
    """Check if user-local ~/.ollama/models has manifests even when system ollama.service is empty."""
    base = os.path.expanduser("~/.ollama/models/manifests/registry.ollama.ai/library")
    if not os.path.isdir(base):
        return []
    found = []
    try:
        for name in sorted(os.listdir(base)):
            subdir = os.path.join(base, name)
            if os.path.isdir(subdir):
                for tag in sorted(os.listdir(subdir)):
                    found.append(f"{name}:{tag}")
    except OSError:
        pass
    return found


def match_model(target, available):
    """Match a requested model name against locally installed models."""
    if not available:
        return target or DEFAULT_MODEL
    if not target:
        return available[0]
    if target in available:
        return target

    target_norm = target.lower().replace("-", ":")
    for model in available:
        if model.lower().replace("-", ":") == target_norm:
            return model

    target_base = target.split(":")[0].split("-")[0].lower()
    for model in available:
        model_base = model.split(":")[0].split("-")[0].lower()
        if target_base == model_base:
            return model

    for model in available:
        if target_norm in model.lower() or model.lower() in target_norm:
            return model

    for preferred in ("qwen", "llama", "deepseek", "codellama"):
        for model in available:
            if preferred in model.lower():
                return model

    return available[0]


def _emit_status(on_status, stage, log_msg=None):
    if on_status is not None:
        try:
            on_status(stage, log_msg)
        except Exception:
            pass


def _ask_confirm(on_confirm, title, detail):
    if on_confirm is None:
        return False
    try:
        return bool(on_confirm(title, detail))
    except Exception:
        return False


def _query_lmstudio_models(ep, configured_model="", auto_load=False, on_status=None):
    if not _port_open(ep["lms_host"], ep["lms_port"]):
        return False, []
    try:
        data = _http_get_json(f"{ep['lms_base']}/v1/models") or {}
        loaded = [m.get("id") for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
        if loaded:
            return True, loaded

        try:
            data_v0 = _http_get_json(f"{ep['lms_base']}/api/v0/models") or {}
            v0_list = data_v0.get("data", []) if isinstance(data_v0, dict) else data_v0
            models_v0 = [
                m.get("id")
                for m in (v0_list or [])
                if isinstance(m, dict) and m.get("id") and m.get("type") != "embeddings"
            ]
            if models_v0:
                if auto_load:
                    lms_bin = find_lms()
                    target = match_model(configured_model, models_v0)
                    if lms_bin and target:
                        _emit_status(on_status, f"Loading {target} in LM Studio…", f"Loading LM Studio model '{target}'…")
                        flags = sp.CREATE_NO_WINDOW if is_windows() else 0
                        try:
                            sp.run(
                                [lms_bin, "load", target, "-y"],
                                capture_output=True,
                                text=True,
                                timeout=20,
                                creationflags=flags,
                            )
                        except Exception:
                            pass
                return True, models_v0
        except Exception:
            pass
        return True, []
    except Exception:
        return False, []


def _query_ollama_models(ep):
    if _port_open(ep["oll_host"], ep["oll_port"]):
        try:
            data = _http_get_json(f"{ep['oll_base']}/api/tags") or {}
            models = [m.get("name") for m in data.get("models", []) if isinstance(m, dict) and m.get("name")]
            return True, models
        except Exception:
            pass
    return False, []


def invalidate_backend_cache():
    with _BACKEND_LOCK:
        _backend_cache["ts"] = 0.0
        _backend_cache["value"] = None


def detect_backend(force_refresh=False):
    """Cached local backend detection returning ('lmstudio' | 'ollama', model, endpoint_url)."""
    now = time.monotonic()
    with _BACKEND_LOCK:
        cached = _backend_cache["value"]
        if not force_refresh and cached and (now - _backend_cache["ts"]) < BACKEND_CACHE_TTL:
            return cached

    ep = _endpoints()
    config = load_config()
    configured = os.environ.get("OWL_MODEL") or config.get("model") or ""
    preferred_backend = os.environ.get("OWL_BACKEND") or config.get("backend") or ""

    lms_running, lms_models = (False, [])
    if preferred_backend != "ollama":
        lms_running, lms_models = _query_lmstudio_models(ep, configured_model=configured, auto_load=False)
    if preferred_backend != "ollama" and lms_running and lms_models:
        result = ("lmstudio", match_model(configured, lms_models), ep["lms_chat"])
    else:
        oll_running, oll_models = _query_ollama_models(ep)
        if oll_running and oll_models:
            result = ("ollama", match_model(configured, oll_models), ep["oll_chat"])
        elif find_ollama():
            result = ("ollama", configured or DEFAULT_MODEL, ep["oll_chat"])
        else:
            result = ("lmstudio", configured or DEFAULT_MODEL, ep["lms_chat"])

    with _BACKEND_LOCK:
        _backend_cache["ts"] = now
        _backend_cache["value"] = result
    return result


def get_model_name():
    _, model, _ = detect_backend()
    return model


def _validate_ollama_model_name(model_name):
    name = (model_name or "").strip()
    if not _OLLAMA_MODEL_RE.fullmatch(name) or ".." in name:
        return "", "Enter a valid Ollama model name, such as 'llama3.2:3b'."
    return name, ""


def list_ollama_models():
    """Return (models, error) from the consented local Ollama installation."""
    if not allowed("local_ollama"):
        return [], "Local Ollama access was not granted during install."
    ep = _endpoints()
    running, models = _query_ollama_models(ep)
    if running:
        return sorted(set(models), key=str.lower), ""
    if not _ensure_ollama_daemon(ep):
        return [], "Ollama is not available. Start Ollama and refresh the model list."
    running, models = _query_ollama_models(ep)
    if running:
        return sorted(set(models), key=str.lower), ""
    return [], "Could not read installed models from the local Ollama server."


def select_ollama_model(model_name):
    """Persist a switch to an already-installed Ollama model."""
    if not allowed("local_ollama"):
        return False, "Local Ollama access was not granted during install."
    name, error = _validate_ollama_model_name(model_name)
    if error:
        return False, error
    models, error = list_ollama_models()
    if error:
        return False, error
    if name not in models:
        return False, f"'{name}' is not installed in Ollama. Paste its model name below and choose Install."
    config = load_config()
    config["model"] = name
    config["backend"] = "ollama"
    save_config(config)
    os.environ["OWL_MODEL"] = name
    os.environ["OWL_BACKEND"] = "ollama"
    invalidate_backend_cache()
    return True, f"Switched to Ollama model '{name}'."


def pull_ollama_model(model_name, on_status=None, on_confirm=None):
    """Confirm, pull, and select a user-specified Ollama model."""
    if not allowed("local_ollama"):
        return False, "Local Ollama access was not granted during install."
    if not allowed("ollama_model_download"):
        return False, f"Model downloads were not granted during install. Re-run '{sys.executable} install.py' to grant this permission."
    name, error = _validate_ollama_model_name(model_name)
    if error:
        return False, error
    ollama_bin = find_ollama()
    if not ollama_bin:
        return False, "Ollama is not installed or its executable could not be found."
    ep = _endpoints()
    if not _ensure_ollama_daemon(ep, on_status=on_status):
        return False, "Could not start the local Ollama server. Start Ollama and try again."
    if not _ask_confirm(
        on_confirm,
        "Install Ollama Model?",
        f"Ollama will download model weights for:\n\n{name}\n\nThis may use significant disk space and internet bandwidth.",
    ):
        return False, "Model installation cancelled."
    try:
        pulled = _pull_ollama_with_progress(ollama_bin, name, on_status=on_status)
    except Exception as exc:
        return False, f"Could not install '{name}': {exc}"
    if not pulled:
        return False, f"Ollama could not install '{name}'. Check the model name, connection, and disk space."
    config = load_config()
    config["model"] = name
    config["backend"] = "ollama"
    save_config(config)
    os.environ["OWL_MODEL"] = name
    os.environ["OWL_BACKEND"] = "ollama"
    invalidate_backend_cache()
    return True, f"Installed and switched to Ollama model '{name}'."


def _ensure_ollama_daemon(ep, on_status=None):
    if _port_open(ep["oll_host"], ep["oll_port"]):
        return True
    ollama_bin = find_ollama()
    if not ollama_bin:
        return False
    _emit_status(on_status, "Starting local Ollama daemon…", "Starting local Ollama server ('ollama serve')…")
    try:
        flags = sp.CREATE_NO_WINDOW if is_windows() else 0
        sp.Popen(
            [ollama_bin, "serve"],
            creationflags=flags,
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
        )
        for _ in range(6):
            time.sleep(0.35)
            if _port_open(ep["oll_host"], ep["oll_port"], timeout=0.3):
                return True
    except Exception:
        pass
    return False


def _pull_ollama_with_progress(ollama_bin, model_name, on_status=None):
    """Run `ollama pull` while streaming clean progress updates to the GUI."""
    _emit_status(on_status, f"Pulling {model_name}…", f"Starting download: ollama pull {model_name}")
    flags = sp.CREATE_NO_WINDOW if is_windows() else 0
    proc = sp.Popen(
        [ollama_bin, "pull", model_name],
        stdout=sp.PIPE,
        stderr=sp.STDOUT,
        text=True,
        errors="replace",
        creationflags=flags,
    )
    last_pct = -10
    last_stage = ""
    if proc.stdout is not None:
        for raw_line in proc.stdout:
            clean = _ANSI_RE.sub("", raw_line).strip()
            if not clean:
                continue
            pct_match = re.search(r"(\d{1,3})%", clean)
            if pct_match:
                pct = int(pct_match.group(1))
                if pct >= last_pct + 10 or pct == 100:
                    last_pct = pct
                    _emit_status(on_status, f"Pulling {model_name}: {pct}%", f"Pulling {model_name}: {pct}%")
                else:
                    _emit_status(on_status, f"Pulling {model_name}: {pct}%", None)
            elif clean != last_stage and len(clean) < 90:
                last_stage = clean
                _emit_status(on_status, f"Pulling {model_name}…", clean)
    return proc.wait() == 0


def ensure_model(fallback=None, on_status=None, on_confirm=None):
    """Consent-gated local model readiness check with live status and confirmation."""
    with _MODEL_INIT_LOCK:
        _emit_status(on_status, "Checking permissions…", None)
        if not allowed("local_ollama"):
            return False, format_solution(
                "security",
                "Local AI backend access was not granted during install.",
                f"Run '{sys.executable} install.py' and grant local Ollama access.",
            )

        ep = _endpoints()
        configured = os.environ.get("OWL_MODEL") or load_config().get("model") or ""

        _emit_status(on_status, f"Probing LM Studio ({ep['lms_host']}:{ep['lms_port']})…", None)
        lms_running, lms_models = _query_lmstudio_models(
            ep, configured_model=configured, auto_load=True, on_status=on_status
        )
        if lms_running and lms_models:
            chosen = match_model(configured, lms_models)
            invalidate_backend_cache()
            return True, f"LM Studio model '{chosen}' ready at {ep['lms_host']}:{ep['lms_port']}"

        _emit_status(on_status, f"Probing Ollama ({ep['oll_host']}:{ep['oll_port']})…", None)
        oll_running, oll_models = _query_ollama_models(ep)
        if not oll_running and find_ollama():
            if _ensure_ollama_daemon(ep, on_status=on_status):
                oll_running, oll_models = _query_ollama_models(ep)

        if oll_running and oll_models:
            chosen = match_model(configured, oll_models)
            invalidate_backend_cache()
            return True, f"Ollama model '{chosen}' ready at {ep['oll_host']}:{ep['oll_port']}"

        ollama_bin = find_ollama()
        if ollama_bin:
            try:
                flags = sp.CREATE_NO_WINDOW if is_windows() else 0
                res = sp.run(
                    [ollama_bin, "list"],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=True,
                    creationflags=flags,
                ).stdout
                lines = [line.split()[0] for line in res.splitlines()[1:] if line.strip()]
                if lines:
                    chosen = match_model(configured, lines)
                    invalidate_backend_cache()
                    return True, f"Ollama model '{chosen}' ready"
            except Exception:
                pass

        # Never silently trigger a multi-GB pull; require explicit confirmation first.
        target_pull = configured or FALLBACK_OLLAMA_MODEL
        user_manifests = _user_ollama_manifests()
        if ollama_bin and allowed("ollama_model_download"):
            confirmed = _ask_confirm(
                on_confirm,
                "Download Local AI Model?",
                f"No model is currently available on {ep['oll_host']}:{ep['oll_port']}.\n\n"
                f"Action: run 'ollama pull {target_pull}'\n"
                "This downloads model weights to Ollama's local storage.",
            )
            if confirmed:
                if _pull_ollama_with_progress(ollama_bin, target_pull, on_status=on_status):
                    invalidate_backend_cache()
                    return True, f"Ollama model '{target_pull}' downloaded and ready"
                return False, format_solution(
                    "processing",
                    f"Failed to pull Ollama model '{target_pull}'.",
                    f"Check internet/disk space or run manually: ollama pull {target_pull}",
                )

        if lms_running:
            return False, format_solution(
                "processing",
                f"LM Studio is running at {ep['lms_host']}:{ep['lms_port']}, but no model is loaded.",
                f"Load '{configured or DEFAULT_MODEL}' in LM Studio's Local Server tab.",
            )

        if oll_running or ollama_bin:
            if user_manifests:
                hint = (
                    f"Found user models ({', '.join(user_manifests[:3])}) in ~/.ollama/models, "
                    f"while Ollama service has none. Run 'ollama pull {user_manifests[0]}' or "
                    "configure OLLAMA_MODELS=~/.ollama/models."
                )
            else:
                hint = f"Run 'ollama pull {target_pull}' (or start LM Studio on port {ep['lms_port']})."
            return False, format_solution("processing", "Ollama is running, but no models are installed.", hint)

        return False, format_solution(
            "processing",
            f"No local AI server detected at {ep['lms_host']}:{ep['lms_port']} or {ep['oll_host']}:{ep['oll_port']}.",
            "Run 'ollama serve' or start LM Studio's Local Server on port 1234.",
        )


def _resolve_rag_db_path(on_confirm=None):
    """Locate python_rag.db respecting data_dir consent and confirmation before copying."""
    addon_root = _resolve_addon_root()
    seed_db = os.path.join(addon_root, "data", "python_rag.db") if addon_root else None

    if allowed("data_dir"):
        user_rag_dir = os.path.join(data_dir(), "rag")
        user_db = os.path.join(user_rag_dir, "python_rag.db")
        if os.path.isfile(user_db):
            return user_db, False
        if seed_db and os.path.isfile(seed_db):
            if on_confirm is not None and _ask_confirm(
                on_confirm,
                "Initialize Local RAG Database?",
                f"Copy pre-built Python docs index to:\n{user_db}\n\n"
                "Cancel keeps using the built-in copy read-only without writing files.",
            ):
                try:
                    os.makedirs(user_rag_dir, mode=0o700, exist_ok=True)
                    shutil.copy2(seed_db, user_db)
                    return user_db, False
                except OSError:
                    pass

    if seed_db and os.path.isfile(seed_db):
        return seed_db, True
    return None, True


def _load_cached_chunks(db_path, read_only=True):
    """Load RAG chunks once into memory and reuse across queries unless file mtime changes."""
    try:
        mtime = os.path.getmtime(db_path)
    except OSError:
        return []
    if _rag_cache["path"] == db_path and _rag_cache["mtime"] == mtime and _rag_cache["chunks"] is not None:
        return _rag_cache["chunks"]

    _ensure_addon_modules()
    if _rag_engine_mod is None:
        return []

    deserialize = _rag_engine_mod._deserialize_vec
    DocChunk = _rag_engine_mod.DocChunk
    chunks = []
    try:
        if read_only:
            uri = f"file:{urllib.request.pathname2url(os.path.abspath(db_path))}?mode=ro"
            conn = sqlite3.connect(uri, uri=True)
        else:
            conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, version, topic, title, content, url, embedding FROM chunks")
            for row in cur.fetchall():
                chunks.append(
                    (
                        DocChunk(
                            chunk_id=row["id"],
                            version=row["version"],
                            topic=row["topic"],
                            title=row["title"],
                            content=row["content"],
                            url=row["url"],
                            embedding=deserialize(row["embedding"]),
                        ),
                        f"{row['title']} {row['content']}".lower(),
                    )
                )
        finally:
            conn.close()
    except Exception:
        return []

    _rag_cache["path"] = db_path
    _rag_cache["mtime"] = mtime
    _rag_cache["chunks"] = chunks
    return chunks


def _fast_embed(text):
    """Get embedding vector from loopback server if port is open, else instant lexical fallback."""
    _ensure_addon_modules()
    if _rag_engine_mod is None:
        return None
    cleaned = (text or "").strip()
    if not cleaned:
        return None

    embed_url = os.environ.get("OWL_EMBED_URL", "http://127.0.0.1:1234/v1/embeddings")
    embed_model = os.environ.get("OWL_EMBED_MODEL", "text-embedding-nomic-embed-text-v1.5")

    if _is_loopback_url(embed_url):
        parsed = urllib.parse.urlparse(embed_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if _port_open(host, port, timeout=0.15):
            body = json.dumps({"model": embed_model, "input": cleaned}).encode("utf-8")
            req = urllib.request.Request(
                embed_url,
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with _local_opener().open(req, timeout=EMBED_TIMEOUT_SEC) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("data"):
                        emb = data["data"][0].get("embedding")
                        if emb:
                            return emb
            except Exception:
                pass

    return _rag_engine_mod.EmbeddingClient()._lexical_vector(cleaned)


def _retrieve_rag_context(query_text, top_k=2):
    _ensure_addon_modules()
    if _rag_engine_mod is None:
        return ""
    retriever = _rag_engine_mod.RAGRetriever
    dummy = retriever.__new__(retriever)
    if not dummy.is_python_relevant(query_text):
        return ""

    db_path, read_only = _resolve_rag_db_path()
    if not db_path:
        return ""
    chunks = _load_cached_chunks(db_path, read_only=read_only)
    if not chunks:
        return ""

    query_vec = _fast_embed(query_text)
    if not query_vec:
        return ""

    tokens = re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_-]+\b", query_text.lower())
    stopwords = {"python", "import", "from", "the", "and", "for", "with", "exit", "code", "status", "command"}
    keywords = {t for t in tokens if len(t) >= 3 and t not in stopwords}
    cosine = _rag_engine_mod.cosine_similarity

    scored = []
    for chunk, lowered_text in chunks:
        score = cosine(query_vec, chunk.embedding)
        if keywords:
            for kw in keywords:
                if re.search(rf"\b{re.escape(kw)}\b", lowered_text):
                    score += 0.30
        if score >= 0.25:
            scored.append((chunk, score))

    if not scored:
        return ""
    scored.sort(key=lambda item: item[1], reverse=True)
    lines = ["\n[UP-TO-DATE PYTHON DOCUMENTATION CONTEXT]"]
    for idx, (chunk, _score) in enumerate(scored[:top_k], 1):
        lines.append(f"--- Document [{idx}]: {chunk.title} (Python {chunk.version}) ---")
        lines.append(f"Source: {chunk.url}")
        lines.append(chunk.content.strip())
        lines.append("")
    lines.append("[END DOCUMENTATION CONTEXT]\n")
    return "\n".join(lines)


ENHANCED_SYSTEM_PROMPT = """You are Owl, an ultra-precise, calm terminal copilot and code reviewer.

When a terminal command or user question arrives:
1. State the exact status, error cause, shell escaping quirk, or Python version conflict concisely.
2. When relevant, point out cleaner or safer alternatives.
3. Keep replies crisp and focused (2-4 sentences when possible). Never output internal thinking scratchpads.
4. Do not request or send data off this machine.
5. Never apply or claim silent changes to any user file. If a fix requires modifying or deleting a file, show the exact file path and minimal proposed change first and ask the user to confirm before anything is applied.
"""


def build_messages(memory, base_system_prompt, max_chat_messages=30):
    """Build prompt messages enriched with guardrails, active Python version, and RAG."""
    _ensure_addon_modules()
    last_action = memory.actions[-1] if memory.actions else None
    last_user = memory.messages[-1]["content"] if memory.messages else ""
    cwd = last_action["cwd"] if last_action else ""
    py_ver = get_active_python_version(cwd)

    prompt_base = ENHANCED_SYSTEM_PROMPT if addon_available() else base_system_prompt
    if _guardrails_mod is not None:
        prompt_base = _guardrails_mod.format_guardrail_prompt(prompt_base)

    prompt_base += f"\n[ACTIVE ENVIRONMENT]\nActive Python Interpreter: Python {py_ver}\n"

    query_text = (
        f"{last_user}\n"
        f"{last_action['cmd'] if last_action else ''}\n"
        f"{last_action['output'] if last_action else ''}"
    )
    rag_context = _retrieve_rag_context(query_text, top_k=2)
    if rag_context:
        prompt_base += "\n" + rag_context
        prompt_base += (
            f"\n[VERSION-AWARE INSTRUCTION]\n"
            f"The user is running Python {py_ver}. Verify syntax and modules against Python {py_ver}:\n"
            f"- If a syntax feature requires Python 3.12+ (PEP 701 / PEP 695) on Python {py_ver} (< 3.12), "
            f"warn and give the Python {py_ver}-compatible equivalent.\n"
            f"- If a module removed in Python 3.13 (PEP 594: cgi, distutils, pipes) is used on {py_ver}, "
            f"warn of future removal and suggest the modern replacement.\n"
        )

    system = prompt_base + "\n\nSession command history:\n" + memory.action_digest()
    recent = memory.messages[-max_chat_messages:]
    return [{"role": "system", "content": system}] + recent


class _ThinkFilter:
    """Stateful stream filter that strips <think>...</think> even across chunk boundaries."""

    def __init__(self):
        self.in_think = False
        self.buf = ""

    def feed(self, chunk):
        if not chunk:
            return ""
        self.buf += chunk
        out = []
        while self.buf:
            if self.in_think:
                end_idx = self.buf.find("</think>")
                if end_idx == -1:
                    if len(self.buf) > 8:
                        self.buf = self.buf[-8:]
                    break
                self.buf = self.buf[end_idx + len("</think>") :].lstrip()
                self.in_think = False
            else:
                start_idx = self.buf.find("<think>")
                if start_idx == -1:
                    hold = 0
                    for k in range(min(len("<think>") - 1, len(self.buf)), 0, -1):
                        if "<think>".startswith(self.buf[-k:]):
                            hold = k
                            break
                    if hold:
                        out.append(self.buf[:-hold])
                        self.buf = self.buf[-hold:]
                    else:
                        out.append(self.buf)
                        self.buf = ""
                    break
                if start_idx > 0:
                    out.append(self.buf[:start_idx])
                self.buf = self.buf[start_idx + len("<think>") :]
                self.in_think = True
        return "".join(out)

    def flush(self):
        if self.in_think:
            self.buf = ""
            return ""
        rem = self.buf
        self.buf = ""
        return rem


def stream_chat(messages, fallback=None):
    """Stream AI response using guardrails, loopback-only local backend, and think filtering."""
    if not allowed("local_ollama"):
        yield format_solution(
            "security",
            "Local Ollama access was not granted during install.",
            f"Run '{sys.executable} install.py' and grant local Ollama access.",
        )
        return

    _ensure_addon_modules()
    latest_user = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            latest_user = msg.get("content", "")
            break

    if (
        _guardrails_mod is not None
        and latest_user
        and not latest_user.startswith("A command just ran in the terminal.")
    ):
        courtesy = _guardrails_mod.check_courtesy(latest_user)
        if courtesy:
            yield courtesy
            return
        is_allowed, refusal = _guardrails_mod.validate_input(latest_user)
        if not is_allowed:
            yield refusal
            return

    backend, model_name, endpoint_url = detect_backend()
    if not _is_loopback_url(endpoint_url):
        yield format_solution(
            "security",
            f"Blocked non-loopback model endpoint: {endpoint_url}",
            "Unset remote OWL_OLLAMA_HOST / OWL_LMSTUDIO_HOST or use 127.0.0.1.",
        )
        return

    prepared_messages = []
    for idx, msg in enumerate(messages):
        m_copy = dict(msg)
        if idx == len(messages) - 1 and m_copy.get("role") == "user":
            content = m_copy.get("content", "")
            if not content.startswith("/no_think"):
                m_copy["content"] = "/no_think\n" + content
        prepared_messages.append(m_copy)

    if backend == "lmstudio":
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
            think_filter = _ThinkFilter()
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
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    r_chunk = delta.get("reasoning_content") or ""
                    if r_chunk:
                        fallback_reasoning.append(r_chunk)
                    chunk = delta.get("content") or ""
                    cleaned = think_filter.feed(chunk)
                    if cleaned:
                        content_emitted = True
                        yield cleaned
            tail = think_filter.flush()
            if tail:
                content_emitted = True
                yield tail
            if not content_emitted and fallback_reasoning:
                full_r = "".join(fallback_reasoning).strip()
                sentences = [s.strip() for s in full_r.split(".") if s.strip()]
                if sentences:
                    yield ". ".join(sentences[-2:]) + "."
            return
        except Exception as exc:
            invalidate_backend_cache()
            ep = _endpoints()
            if not _port_open(ep["oll_host"], ep["oll_port"]):
                yield format_solution("processing", f"Error connecting to LM Studio ({endpoint_url}): {exc}")
                return
            backend = "ollama"
            endpoint_url = ep["oll_chat"]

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
        think_filter = _ThinkFilter()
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
                chunk = think_filter.feed(message.get("content") or "")
                if chunk:
                    yield chunk
                if payload.get("done"):
                    break
        tail = think_filter.flush()
        if tail:
            yield tail
        return
    except urllib.error.URLError:
        invalidate_backend_cache()

    if fallback is not None:
        yield from fallback(messages)
        return

    yield format_solution(
        "processing",
        "Local AI model server not detected at 127.0.0.1:1234 or 127.0.0.1:11434.",
    )
