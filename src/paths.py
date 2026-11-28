import json
import os
import sys
import tempfile

APP_ID = "owl"
CONFIG_NAME = "config.json"


def is_windows():
    return os.name == "nt"


def project_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def home_dir():
    return os.path.expanduser("~")


def config_dir():
    if is_windows():
        base = os.environ.get("APPDATA") or os.path.join(home_dir(), "AppData", "Roaming")
        return os.path.join(base, APP_ID)
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home_dir(), ".config")
    return os.path.join(base, APP_ID)


def data_dir():
    if is_windows():
        base = os.environ.get("LOCALAPPDATA") or os.path.join(home_dir(), "AppData", "Local")
        return os.path.join(base, APP_ID)
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(home_dir(), ".local", "share")
    return os.path.join(base, APP_ID)


def config_path():
    return os.path.join(config_dir(), CONFIG_NAME)


def env_script_path():
    name = "env.ps1" if is_windows() else "env.sh"
    return os.path.join(config_dir(), name)


def load_config():
    path = config_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
            return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_config(data):
    os.makedirs(config_dir(), mode=0o700, exist_ok=True)
    path = config_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def python_exe():
    configured = load_config().get("python_exe")
    if configured and os.path.isfile(configured):
        return configured
    return sys.executable


def command_db_path():
    name = "windows_commands_db.json" if is_windows() else "linux_commands_db.json"
    return os.path.join(data_dir(), name)


def make_session_dir():
    candidates = []
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and os.path.isdir(runtime):
        candidates.append(os.path.join(runtime, APP_ID))
    candidates.append(os.path.join(tempfile.gettempdir(), APP_ID))
    for parent in candidates:
        try:
            os.makedirs(parent, mode=0o700, exist_ok=True)
            path = tempfile.mkdtemp(prefix="owl.", dir=parent)
            try:
                os.chmod(path, 0o700)
            except OSError:
                pass
            return path
        except OSError:
            continue
    return tempfile.mkdtemp(prefix="owl.")
