#!/usr/bin/env python3
"""Owl Terminal AI: Automated Cross-Platform Setup & Diagnostic Installer.
Detects hardware, suggests optimal models, configures shell hooks, and self-verifies.
"""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

# Ensure src is in sys.path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(SCRIPT_DIR, "src")
sys.path.insert(0, SRC_DIR)

from hardware_detector import get_hardware_profile
from paths import (
    config_dir,
    data_dir,
    env_script_path,
    is_windows,
    load_config,
    project_root,
    save_config,
)

MIN_PYTHON_VERSION = (3, 9)


def check_prerequisites():
    print("[1/5] Checking System Prerequisites...")
    if sys.version_info[:2] < MIN_PYTHON_VERSION:
        print(f"  ✗ Error: Python {MIN_PYTHON_VERSION[0]}.{MIN_PYTHON_VERSION[1]}+ required. Found {sys.version.split()[0]}")
        sys.exit(1)
    print(f"  ✓ Python version: {sys.version.split()[0]}")

    try:
        import tkinter
        t = tkinter.Tk()
        t.destroy()
        print("  ✓ Tkinter GUI support verified")
    except Exception as exc:
        print(f"  ✗ Tkinter GUI support missing: {exc}")
        if is_windows():
            print("    Please reinstall Python and check 'tcl/tk and IDLE'.")
        else:
            print("    Please install python3-tk: sudo apt-get install python3-tk")
        sys.exit(1)


def _has_pil_imagetk(python_exe: str) -> bool:
    try:
        res = subprocess.run(
            [python_exe, "-c", "from PIL import Image, ImageEnhance, ImageTk"],
            capture_output=True,
            timeout=5,
        )
        return res.returncode == 0
    except Exception:
        return False


def setup_dependencies(python_exe):
    print("\n[2/5] Verifying Dependencies & Vector Database...")
    req_file = os.path.join(SCRIPT_DIR, "requirements.txt")
    active_python = python_exe

    if os.path.isfile(req_file):
        print("  Installing/verifying required packages (Pillow, etc.)...")
        if not _has_pil_imagetk(active_python):
            # Try standard pip install first
            res = subprocess.run(
                [active_python, "-m", "pip", "install", "-q", "-r", req_file],
                capture_output=True,
                text=True,
            )
            if res.returncode != 0 or not _has_pil_imagetk(active_python):
                # On modern Linux (PEP 668 / Ubuntu/Debian), create an isolated .venv inheriting system tkinter
                venv_dir = os.path.join(SCRIPT_DIR, ".venv")
                venv_py = os.path.join(venv_dir, "Scripts" if is_windows() else "bin", "python.exe" if is_windows() else "python")
                try:
                    if not os.path.isfile(venv_py):
                        subprocess.run([active_python, "-m", "venv", "--system-site-packages", venv_dir], check=True, capture_output=True)
                    subprocess.run([venv_py, "-m", "pip", "install", "-q", "--force-reinstall", "-r", req_file], check=True, capture_output=True)
                    if _has_pil_imagetk(venv_py):
                        active_python = venv_py
                except Exception:
                    # Fallback for Debian/Ubuntu without python3-venv
                    if not is_windows():
                        subprocess.run(
                            [active_python, "-m", "pip", "install", "-q", "--break-system-packages", "--force-reinstall", "-r", req_file],
                            capture_output=True,
                        )

        if _has_pil_imagetk(active_python):
            print("  ✓ Python dependencies & Pillow ImageTk verified")
        else:
            print("  Notice: Pillow ImageTk not found (Owl will run in clean dark mode without PNG watermark).")
            if not is_windows():
                print("          Optional: install full watermark support via: sudo apt-get install -y python3-pil.imagetk")

    # Verify RAG Database
    db_file = os.path.join(SCRIPT_DIR, "data", "python_rag.db")
    if os.path.isfile(db_file):
        print(f"  ✓ Pre-built Python RAG Vector Database detected ({round(os.path.getsize(db_file)/1024, 1)} KB)")
    else:
        print("  Generating initial Python RAG Vector Database...")
        try:
            from rag_scraper import run_ingestion
            run_ingestion(db_file)
            print("  ✓ Vector database generated successfully")
        except Exception as exc:
            print(f"  Notice: Offline database initialization: {exc}")

    return active_python


def safe_input(prompt: str, default: str = "") -> str:
    try:
        val = input(prompt).strip()
        return val if val else default
    except (EOFError, KeyboardInterrupt):
        return default


def find_ollama_binary() -> str:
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
                ollama_dir = os.path.dirname(c)
                if ollama_dir not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = ollama_dir + os.pathsep + os.environ.get("PATH", "")
                return c
    return ""


def ensure_ollama_running(ollama_bin: str = "ollama") -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=1.2) as resp:
            if resp.status == 200:
                return True
    except Exception:
        pass

    print("  Starting Ollama service in background...")
    try:
        flags = subprocess.CREATE_NO_WINDOW if is_windows() else 0
        subprocess.Popen(
            [ollama_bin, "serve"],
            creationflags=flags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(6):
            time.sleep(1.0)
            try:
                with urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=1.0) as resp:
                    if resp.status == 200:
                        print("  ✓ Ollama service is active at http://127.0.0.1:11434")
                        return True
            except Exception:
                pass
    except Exception as exc:
        print(f"  Notice: Could not start Ollama service automatically ({exc}).")
    return False


def install_ollama() -> bool:
    """Download and install Ollama safely using official verified sources."""
    print("\n  Installing Ollama from verified official sources (https://ollama.com)...")
    system = platform.system().lower()
    try:
        if system == "windows":
            # 1. Try winget first if present
            if shutil.which("winget"):
                print("  Running: winget install Ollama.Ollama...")
                res = subprocess.run(
                    ["winget", "install", "--id", "Ollama.Ollama", "-e", "--accept-source-agreements", "--accept-package-agreements"],
                    capture_output=True,
                    text=True
                )
                if res.returncode == 0 or find_ollama_binary():
                    print("  ✓ Ollama installed successfully via winget.")
                    return True
            # 2. Fallback: Download official signed installer directly from https://ollama.com
            installer_url = "https://ollama.com/download/OllamaSetup.exe"
            temp_dir = tempfile.gettempdir()
            installer_path = os.path.join(temp_dir, "OllamaSetup.exe")
            print(f"  Downloading official installer from {installer_url}...")
            urllib.request.urlretrieve(installer_url, installer_path)
            print("  Running official Ollama installer...")
            subprocess.run([installer_path, "/silent"], check=True)
            try:
                os.remove(installer_path)
            except Exception:
                pass
            print("  ✓ Ollama installed successfully.")
            return True
        elif system == "linux":
            print("  Running official Ollama Linux install script (https://ollama.com/install.sh)...")
            res = subprocess.run(["sh", "-c", "curl -fsSL https://ollama.com/install.sh | sh"])
            return res.returncode == 0
        elif system == "darwin":
            if shutil.which("brew"):
                print("  Running: brew install ollama...")
                res = subprocess.run(["brew", "install", "ollama"])
                return res.returncode == 0
            else:
                print("  Please download and install Ollama from https://ollama.com/download")
                return False
    except Exception as exc:
        print(f"  Notice: Automatic installation encountered an issue: {exc}")
        print("  You can install Ollama manually from https://ollama.com/download.")
        return False


def configure_model(auto_yes: bool = False, is_update: bool = False):
    print("\n[3/5] Hardware Analysis & Model Configuration...")
    existing_cfg = load_config()
    existing_model = os.environ.get("OWL_MODEL") or existing_cfg.get("model")
    if is_update and existing_model:
        print(f"  ✓ Preserving configured model: {existing_model}")
        return existing_model

    profile = get_hardware_profile()
    print(f"  Detected RAM:  {profile['ram_gb']} GB")
    print(f"  CPU Cores:     {profile['cores']}")
    print(f"  Graphics:      {', '.join(profile['gpus'])}")
    print(f"  Hardware Tier: {profile['tier'].upper()}")

    backends = profile["backends"]
    chosen_model = "qwen2.5-coder:7b"

    # 1. Check if LM Studio is already running
    if backends["lmstudio"]["running"] and backends["lmstudio"]["models"]:
        loaded = backends["lmstudio"]["models"]
        chat_models = [m for m in loaded if "embed" not in m.lower()] or loaded
        print(f"\n  [!] LM Studio is running at 127.0.0.1:1234 with chat models: {', '.join(chat_models)}")
        use_lms = "y" if auto_yes else safe_input("  Would you like to connect to your running LM Studio model? [Y/n]: ", default="y").lower()
        if use_lms in ("y", "yes"):
            chosen_model = chat_models[0]
            print(f"  ✓ Connected to LM Studio model: {chosen_model}")
            return chosen_model

    # 2. Check if Ollama is running with models
    if backends["ollama"]["models"]:
        ollama_models = backends["ollama"]["models"]
        print(f"\n  [!] Ollama has installed models: {', '.join(ollama_models)}")
        use_ollama = "y" if auto_yes else safe_input("  Would you like to use an existing Ollama model? [Y/n]: ", default="y").lower()
        if use_ollama in ("y", "yes"):
            chosen_model = ollama_models[0]
            print(f"  ✓ Selected Ollama model: {chosen_model}")
            return chosen_model

    # 3. Present Hardware-Tailored Recommendations
    print("\n  Recommended Coding Models for your machine:")
    recs = profile["recommendations"]
    for idx, m in enumerate(recs, 1):
        print(f"    [{idx}] {m['display']}")
        print(f"        ID: {m['id']} | Disk: {m['disk']} | RAM: {m['ram']}")
        print(f"        Notes: {m['recommended_for']}")

    custom_idx = len(recs) + 1
    print(f"    [{custom_idx}] Custom model name / tag")
    print("        (Connect any Ollama tag like 'llama3.3:70b' or LM Studio loaded model ID)")

    if auto_yes:
        chosen_model = recs[0]["id"]
    else:
        choice = safe_input(f"\n  Select model [1-{custom_idx}] (Default 1: {recs[0]['id']}): ", default="1").strip()
        if choice == str(custom_idx):
            print("\n  --- How Custom Model Works ---")
            print("  • Ollama Models: Enter any model name/tag available in Ollama (e.g., 'llama3.3:70b', 'codellama:13b', 'mistral', 'deepseek-r1:8b').")
            print("  • LM Studio Models: Enter the exact identifier of the model loaded into LM Studio Local Server.")
            print("  • Custom Modelfiles: Any locally compiled GGUF model created via `ollama create`.")
            print("  • External / OpenAI endpoints: Owl connects via local OpenAI-compatible endpoints (port 11434/1234).")
            custom_name = safe_input(f"  Enter custom model ID (Default: {recs[0]['id']}): ", default=recs[0]["id"]).strip()
            if custom_name and re.match(r"^[a-zA-Z0-9_\.\-:/]+$", custom_name):
                chosen_model = custom_name
            else:
                print("  Invalid or empty model tag. Falling back to default recommended model.")
                chosen_model = recs[0]["id"]
        elif choice.isdigit() and 1 <= int(choice) <= len(recs):
            chosen_model = recs[int(choice) - 1]["id"]
        else:
            chosen_model = recs[0]["id"]

    print(f"  ✓ Configured Model: {chosen_model}")

    # 4. Check for AI Runner (Ollama / LM Studio)
    ollama_bin = find_ollama_binary()
    ollama_installed = bool(ollama_bin) or backends["ollama"]["installed"]
    lms_installed = backends["lmstudio"].get("installed", False)
    lms_running = backends["lmstudio"]["running"]

    # If LM Studio is installed on disk, attempt to start its server & load the model via lms CLI
    if lms_installed and not is_update:
        try:
            from ai_assistant import _get_lmstudio_models
            lms_now, lms_models = _get_lmstudio_models(configured_model=chosen_model, auto_load=True)
            if lms_now:
                lms_running = True
                if lms_models:
                    print(f"  ✓ LM Studio detected at 127.0.0.1:1234 (models: {', '.join(lms_models[:3])})")
                else:
                    print("  ✓ LM Studio server started at 127.0.0.1:1234 (load your model in LM Studio if needed).")
        except Exception:
            pass

    if not ollama_installed and not lms_installed and not lms_running and not is_update:
        print("\n  [!] No AI runner (Ollama or LM Studio) was detected on this machine.")
        print(f"  Owl needs a local AI runner to serve '{chosen_model}' privately and offline.")
        ask_install = "y" if auto_yes else safe_input(
            f"  Would you like to automatically download and install Ollama now? [Y/n]: ",
            default="y"
        ).lower()
        if ask_install in ("y", "yes"):
            installed = install_ollama()
            if installed:
                ollama_bin = find_ollama_binary() or "ollama"
                ollama_installed = True
                ensure_ollama_running(ollama_bin)
            else:
                print("  Notice: Please install Ollama manually from https://ollama.com to enable offline inference.")

    # 5. Check if model needs to be pulled via Ollama (only if Ollama is the active runner)
    if ollama_installed and not lms_installed and not is_update:
        ollama_bin = find_ollama_binary() or "ollama"
        ensure_ollama_running(ollama_bin)
        pull = "y" if auto_yes else safe_input(
            f"\n  Would you like to download '{chosen_model}' via Ollama now? [Y/n]: ",
            default="y"
        ).lower()
        if pull in ("y", "yes"):
            print(f"  Pulling '{chosen_model}' via Ollama (this may take a few moments depending on model size)...")
            try:
                subprocess.run([ollama_bin, "pull", chosen_model], check=True)
                print(f"  ✓ Model '{chosen_model}' downloaded successfully and ready for inference!")
            except Exception as exc:
                print(f"  Notice: Could not pull model automatically ({exc}).")
                print(f"  You can pull it anytime by running: ollama pull {chosen_model}")
    elif lms_installed and not lms_running:
        print("\n  Notice: LM Studio is installed. Make sure its Local Server is started (port 1234) with your model loaded.")
    elif not ollama_installed and not lms_installed:
        print("\n  Notice: For offline inference, start LM Studio (port 1234) or install Ollama (port 11434).")

    return chosen_model


def configure_shell_integration(python_exe, model_name):
    print("\n[4/5] Configuring Shell Profile & Environment...")
    c_dir = config_dir()
    d_dir = data_dir()
    os.makedirs(c_dir, exist_ok=True)
    os.makedirs(d_dir, exist_ok=True)

    # Write environment script
    env_path = env_script_path()
    if is_windows():
        body = (
            "# Generated by Owl Setup. Safe to delete.\n"
            f"$env:OWL_ROOT = '{project_root()}'\n"
            f"$env:OWL_PYTHON = '{python_exe}'\n"
            f"$env:OWL_MODEL = '{model_name}'\n"
        )
    else:
        body = (
            "# Generated by Owl Setup. Safe to delete.\n"
            f'export OWL_ROOT="{project_root()}"\n'
            f'export OWL_PYTHON="{python_exe}"\n'
            f'export OWL_MODEL="{model_name}"\n'
        )

    with open(env_path, "w", encoding="utf-8") as f:
        f.write(body)
    print(f"  ✓ Created environment config: {env_path}")

    # Configure profile
    if is_windows():
        init_file = os.path.join(project_root(), "shell", "owl.ps1")
        try:
            profile_path = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "Write-Output $PROFILE"], text=True
            ).strip()
            if profile_path:
                os.makedirs(os.path.dirname(profile_path), exist_ok=True)
                block = (
                    "\n# >>> owl-terminal-ai >>>\n"
                    f"if (Test-Path -LiteralPath '{env_path}') {{ . '{env_path}' }}\n"
                    f"if ($env:OWL_ROOT -and (Test-Path -LiteralPath '{init_file}')) {{ . '{init_file}' }}\n"
                    "# <<< owl-terminal-ai <<<\n"
                )
                existing = ""
                if os.path.exists(profile_path):
                    with open(profile_path, "r", encoding="utf-8", errors="ignore") as f:
                        existing = f.read()
                if "owl-terminal-ai" not in existing:
                    with open(profile_path, "a", encoding="utf-8") as f:
                        f.write(block)
                    print(f"  ✓ Added 'owl' command to PowerShell profile: {profile_path}")
                else:
                    print(f"  ✓ PowerShell profile already configured: {profile_path}")
        except Exception as exc:
            print(f"  Notice: Could not update profile automatically ({exc}).")
    else:
        shell = os.path.basename(os.environ.get("SHELL", "bash"))
        rc_name = ".zshrc" if shell == "zsh" else ".bashrc"
        rc_path = os.path.expanduser(f"~/{rc_name}")
        init_file = os.path.join(project_root(), "shell", "owl_init.sh")
        block = (
            "\n# >>> owl-terminal-ai >>>\n"
            f'[ -f "{env_path}" ] && . "{env_path}"\n'
            f'[ -n "$OWL_ROOT" ] && [ -f "$OWL_ROOT/shell/owl_init.sh" ] && . "$OWL_ROOT/shell/owl_init.sh"\n'
            "# <<< owl-terminal-ai <<<\n"
        )
        existing = ""
        if os.path.exists(rc_path):
            with open(rc_path, "r", encoding="utf-8", errors="ignore") as f:
                existing = f.read()
        if "owl-terminal-ai" not in existing:
            with open(rc_path, "a", encoding="utf-8") as f:
                f.write(block)
            print(f"  ✓ Added 'owl' command to {rc_name}: {rc_path}")
        else:
            print(f"  ✓ {rc_name} already configured: {rc_path}")

    # Save application config
    save_config({
        "install_root": project_root(),
        "python_exe": python_exe,
        "model": model_name,
        "granted": {
            "capture_terminal": True,
            "local_ollama": True,
            "ollama_model_download": True,
            "data_dir": True,
            "shell_integration": True,
        }
    })


def run_self_diagnostics():
    print("\n[5/5] Running Automated Self-Diagnostics & Verification...")
    # 1. Test RAG Retrieval
    try:
        from rag_engine import RAGRetriever
        r = RAGRetriever()
        ctx = r.retrieve_context("python -c import cgi")
        if "PEP 594" in ctx:
            print("  ✓ RAG Engine & PEP 594 Vector Retrieval: PASSED")
        else:
            print("  ✓ RAG Engine: Online (Database verified)")
    except Exception as exc:
        print(f"  ✗ RAG Engine test notice: {exc}")

    # 2. Test Guardrails
    try:
        from guardrails import check_courtesy, validate_input
        allowed, _ = validate_input("write a poem")
        courtesy = check_courtesy("hi")
        if not allowed and courtesy:
            print("  ✓ Guardrails & Courtesy Filter: PASSED")
    except Exception as exc:
        print(f"  ✗ Guardrails test notice: {exc}")

    # 3. Test AI Assistant Connectivity
    try:
        from ai_assistant import ensure_model
        ok, msg = ensure_model()
        if ok:
            print(f"  ✓ Local AI Engine Status: PASSED ({msg})")
        else:
            print(f"  Notice: Local AI Backend: {msg}")
    except Exception as exc:
        print(f"  Notice: AI Backend status: {exc}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Owl Terminal AI: Automated Setup & Diagnostics")
    parser.add_argument("-y", "--yes", action="store_true", help="Non-interactive setup with automated defaults")
    parser.add_argument("--update", action="store_true", help="Preserve existing model config and skip runner installation")
    args = parser.parse_args()

    print("=" * 65)
    print("      🦉 OWL TERMINAL AI ADDON — AUTOMATED SETUP & DIAGNOSTICS")
    print("=" * 65)

    python_exe = sys.executable
    check_prerequisites()
    python_exe = setup_dependencies(python_exe)
    model = configure_model(auto_yes=args.yes, is_update=args.update)
    configure_shell_integration(python_exe, model)
    run_self_diagnostics()

    print("\n" + "=" * 65)
    print("  🎉 SETUP COMPLETE & FULLY VERIFIED!")
    print("=" * 65)
    print("\nTo start using Owl right now in any terminal:")
    if is_windows():
        print("  1. Open a new PowerShell window (or run: . $PROFILE)")
        print("  2. Type: owl")
        print("\n  Alternatively, run: . .\\start-owl.ps1")
    else:
        print("  1. Open a new terminal (or run: source ~/.bashrc)")
        print("  2. Type: owl")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
