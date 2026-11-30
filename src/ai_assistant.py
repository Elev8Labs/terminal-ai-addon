import json
import subprocess as sp
import sys
import urllib.error
import urllib.request

from consent import allowed

try:
    import terminal_ai_bridge as _bridge
except ImportError:
    _bridge = None

MODEL_NAME = "elev8labshq/owl"
MAX_MODEL_OUTPUT = 4000
MAX_ACTIONS_IN_PROMPT = 40
MAX_CHAT_MESSAGES = 30
OLLAMA_HOST = "127.0.0.1"
OLLAMA_PORT = 11434
OLLAMA_CHAT_URL = f"http://{OLLAMA_HOST}:{OLLAMA_PORT}/api/chat"


def _local_opener():
    # Ignore HTTP(S)_PROXY so command history cannot leave this machine.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _ensure_model_fallback():
    """Make sure a local Ollama copy of Owl is present. Never pull unless consented."""
    if not allowed("local_ollama"):
        return False, "Local Ollama access was not granted during install."

    try:
        models = sp.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except FileNotFoundError:
        return False, "Ollama is not installed or not in PATH."
    except sp.CalledProcessError:
        return False, "Unable to communicate with Ollama. Make sure Ollama is running locally."

    if MODEL_NAME in models:
        return True, "ok"

    if allowed("ollama_model_download"):
        try:
            sp.run(["ollama", "pull", MODEL_NAME], check=True)
        except sp.CalledProcessError:
            return False, f"Failed to download '{MODEL_NAME}'."
        return True, "ok"

    return (
        False,
        f"Model '{MODEL_NAME}' is not installed. Owl stays offline unless you pull it yourself "
        f"with: ollama pull {MODEL_NAME}",
    )


def ensure_model(on_status=None, on_confirm=None):
    if _bridge is not None:
        return _bridge.ensure_model(
            fallback=_ensure_model_fallback,
            on_status=on_status,
            on_confirm=on_confirm,
        )
    return _ensure_model_fallback()


def get_model_name():
    if _bridge is not None:
        return _bridge.get_model_name()
    return MODEL_NAME


def list_ollama_models():
    if _bridge is not None:
        return _bridge.list_ollama_models()
    return [], "Ollama model management is unavailable."


def select_ollama_model(model_name):
    if _bridge is not None:
        return _bridge.select_ollama_model(model_name)
    return False, "Ollama model management is unavailable."


def pull_ollama_model(model_name, on_status=None, on_confirm=None):
    if _bridge is not None:
        return _bridge.pull_ollama_model(
            model_name, on_status=on_status, on_confirm=on_confirm
        )
    return False, "Ollama model management is unavailable."


def addon_summary():
    if _bridge is not None:
        return _bridge.addon_summary()
    return "standalone base"


def format_solution(category, issue, detail=""):
    if _bridge is not None:
        return _bridge.format_solution(category, issue, detail)
    return f"{issue}\nMinimal fix: {detail}" if detail else issue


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
        if _bridge is not None:
            return _bridge.build_messages(self, SYSTEM_PROMPT, MAX_CHAT_MESSAGES)
        system = (
            SYSTEM_PROMPT
            + "\n\nSession command history:\n"
            + self.action_digest()
        )
        recent = self.messages[-MAX_CHAT_MESSAGES:]
        return [{"role": "system", "content": system}] + recent


SYSTEM_PROMPT = """You are Owl, a calm terminal copilot.

The user works in their real terminal. This window is your chat.
You remember every command from this session. Use that history when you answer.

When a new command is reported, explain what it did in plain language, briefly.
If it connects to an earlier command, say so.

When the user asks a question, answer from the session history below.
Do not say you cannot see previous commands if they are listed.
Do not request or send data off this machine.
"""


def _stream_chat_fallback(messages):
    if not allowed("local_ollama"):
        yield "Local Ollama access was not granted during install."
        return

    body = json.dumps(
        {
            "model": MODEL_NAME,
            "messages": messages,
            "stream": True,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_CHAT_URL,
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

    transcript = []
    for message in messages:
        role = message.get("role", "user").upper()
        transcript.append(f"{role}:\n{message.get('content', '')}")
    prompt = "\n\n".join(transcript) + "\n\nASSISTANT:\n"

    try:
        proc = sp.Popen(
            ["ollama", "run", MODEL_NAME],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            text=True,
        )
    except FileNotFoundError:
        yield "Ollama is not installed or not in PATH."
        return
    stdout, _ = proc.communicate(prompt)
    if stdout:
        yield stdout


def stream_chat(messages):
    if _bridge is not None:
        yield from _bridge.stream_chat(messages, fallback=_stream_chat_fallback)
        return
    yield from _stream_chat_fallback(messages)


if __name__ == "__main__":
    ok, message = ensure_model()
    print(message)
    sys.exit(0 if ok else 1)
