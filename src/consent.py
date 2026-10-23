from paths import load_config

# Keys stored under config["granted"]. False means the user refused.
DEFAULT_GRANTS = {
    "config_dir": False,
    "data_dir": False,
    "python_venv": False,
    "python_packages": False,
    "shell_integration": False,
    "capture_terminal": False,
    "local_ollama": False,
    "ollama_model_download": False,
    "scan_path_commands": False,
    "powershell_execution_policy": False,
}


def grants():
    cfg = load_config()
    granted = dict(DEFAULT_GRANTS)
    stored = cfg.get("granted") or {}
    if isinstance(stored, dict):
        granted.update({key: bool(stored.get(key, False)) for key in DEFAULT_GRANTS})
    # Developer runs from a sourced hook with no installer yet.
    if not cfg and not os_env_installed():
        granted["capture_terminal"] = True
        granted["local_ollama"] = True
    return granted


def os_env_installed():
    cfg = load_config()
    return bool(cfg.get("install_root"))


def allowed(name):
    return bool(grants().get(name))


def require_runtime():
    """Return (ok, errors) for starting a live Owl session."""
    errors = []
    if not allowed("capture_terminal"):
        errors.append(
            "Owl is not allowed to capture terminal commands. Re-run install.py and grant that permission."
        )
    if not allowed("local_ollama"):
        errors.append(
            "Owl is not allowed to talk to local Ollama. Re-run install.py and grant that permission."
        )
    return (not errors), errors
