"""Hardware Detection & Model Recommendation Engine for Owl Terminal AI.
Detects RAM, CPU cores, GPU capabilities, and installed AI backends.
Recommends optimal local coding models tailored to the host machine.
"""

import ctypes
import json
import os
import platform
import subprocess
import sys
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from paths import is_windows


def get_total_ram_gb() -> float:
    """Returns total physical system RAM in gigabytes."""
    if is_windows():
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / (1024**3), 1)
        except Exception:
            pass

    # Linux /proc/meminfo
    if os.path.exists("/proc/meminfo"):
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return round(kb / (1024**2), 1)
        except Exception:
            pass

    # macOS sysctl
    if platform.system() == "Darwin":
        try:
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=2).strip()
            return round(int(out) / (1024**3), 1)
        except Exception:
            pass

    return 8.0  # safe fallback assumption


def detect_gpus() -> List[str]:
    """Detects available graphics hardware (NVIDIA, AMD, Apple Silicon, Intel)."""
    gpus = []

    # 1. NVIDIA
    flags = subprocess.CREATE_NO_WINDOW if is_windows() else 0
    try:
        out = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True, timeout=2, creationflags=flags)
        lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
        if lines:
            gpus.extend(lines)
            return gpus
    except Exception:
        pass

    # 2. Windows CIM
    if is_windows():
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name"],
                text=True,
                timeout=3,
                creationflags=flags,
            ).strip()
            for line in out.splitlines():
                line = line.strip()
                if line and line not in gpus and not any(k in line.lower() for k in ("remote", "virtual", "rdp")):
                    gpus.append(line)
            if gpus:
                return gpus
        except Exception:
            pass

    # 3. Linux lspci
    if not is_windows() and platform.system() != "Darwin":
        try:
            out = subprocess.check_output(["lspci"], text=True, timeout=2)
            for line in out.splitlines():
                if any(k in line.lower() for k in ("vga compatible", "3d controller")):
                    part = line.split(":", 2)[-1].strip()
                    gpus.append(part)
            if gpus:
                return gpus
        except Exception:
            pass

    # 4. macOS
    if platform.system() == "Darwin":
        try:
            out = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True, timeout=2).strip()
            if "Apple" in out:
                gpus.append(f"Apple Silicon ({out})")
                return gpus
        except Exception:
            pass

    return gpus or ["Standard CPU / Integrated Graphics"]


def _is_lmstudio_installed() -> bool:
    import shutil
    if shutil.which("lms"):
        return True
    candidates = [
        os.path.expanduser("~/.lmstudio"),
        os.path.expanduser("~/.cache/lm-studio"),
    ]
    if is_windows():
        candidates.extend([
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\LM Studio\LM Studio.exe"),
            os.path.expandvars(r"%LOCALAPPDATA%\LM-Studio\LM Studio.exe"),
            r"C:\Program Files\LM Studio\LM Studio.exe",
        ])
    return any(os.path.exists(p) for p in candidates)


def detect_active_backends() -> Dict[str, Any]:
    """Inspects whether LM Studio or Ollama is currently running and what models are loaded."""
    info = {
        "lmstudio": {"installed": _is_lmstudio_installed(), "running": False, "models": []},
        "ollama": {"installed": False, "running": False, "models": []},
    }

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # 1. LM Studio (port 1234)
    try:
        req = urllib.request.Request("http://127.0.0.1:1234/v1/models")
        with opener.open(req, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("id") for m in data.get("data", []) if m.get("id")]
            info["lmstudio"]["installed"] = True
            info["lmstudio"]["running"] = True
            info["lmstudio"]["models"] = models
    except Exception:
        pass

    # 2. Ollama CLI & API (port 11434)
    flags = subprocess.CREATE_NO_WINDOW if is_windows() else 0
    try:
        res = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=3, creationflags=flags)
        if res.returncode == 0:
            info["ollama"]["installed"] = True
            lines = res.stdout.strip().splitlines()
            if len(lines) > 1:
                info["ollama"]["models"] = [l.split()[0] for l in lines[1:] if l.strip()]
    except Exception:
        pass

    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags")
        with opener.open(req, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            info["ollama"]["running"] = True
            if not info["ollama"]["models"]:
                info["ollama"]["models"] = [m.get("name") for m in data.get("models", [])]
    except Exception:
        pass

    return info


MODEL_CATALOG = {
    "low": {
        "tier_name": "Low Specs (<= 8 GB RAM)",
        "models": [
            {
                "id": "qwen2.5-coder:1.5b",
                "display": "Qwen 2.5 Coder 1.5B (RECOMMENDED)",
                "disk": "1.0 GB",
                "ram": "2.5 GB",
                "speed": "Ultra Fast (35-60 tok/s on CPU)",
                "recommended_for": "Laptops & standard machines without dedicated GPU",
            },
            {
                "id": "llama3.2:3b",
                "display": "Llama 3.2 3B (Meta)",
                "disk": "2.0 GB",
                "ram": "4.0 GB",
                "speed": "Fast (20-40 tok/s)",
                "recommended_for": "Meta's lightweight model for general coding and terminal help",
            },
            {
                "id": "llama3.2:1b",
                "display": "Llama 3.2 1B (Meta Ultra-Light)",
                "disk": "1.3 GB",
                "ram": "2.0 GB",
                "speed": "Instant (50+ tok/s on CPU)",
                "recommended_for": "Ultra-low resource environments and embedded systems",
            },
        ],
    },
    "medium": {
        "tier_name": "Standard Specs (8 GB - 16 GB RAM)",
        "models": [
            {
                "id": "qwen2.5-coder:7b",
                "display": "Qwen 2.5 Coder 7B (RECOMMENDED)",
                "disk": "4.7 GB",
                "ram": "6.5 GB",
                "speed": "Balanced & High Accuracy (15-30 tok/s)",
                "recommended_for": "Best daily coding agent with deep Python/C++/Rust understanding",
            },
            {
                "id": "llama3.1:8b",
                "display": "Llama 3.1 8B (Meta Flagship)",
                "disk": "4.9 GB",
                "ram": "8.0 GB",
                "speed": "Fast & High Quality (15-30 tok/s)",
                "recommended_for": "Meta's state-of-the-art 8B model with strong reasoning & syntax",
            },
            {
                "id": "codellama:7b",
                "display": "Code Llama 7B (Meta)",
                "disk": "3.8 GB",
                "ram": "6.0 GB",
                "speed": "Fast (20-35 tok/s)",
                "recommended_for": "Meta's specialized code synthesis and terminal scripting model",
            },
            {
                "id": "llama3.2:3b",
                "display": "Llama 3.2 3B (Meta)",
                "disk": "2.0 GB",
                "ram": "4.0 GB",
                "speed": "Ultra Fast (30-50 tok/s)",
                "recommended_for": "Low resource usage with strong instruction following",
            },
        ],
    },
    "high": {
        "tier_name": "High Performance (>= 24 GB RAM / Dedicated GPU)",
        "models": [
            {
                "id": "qwen2.5-coder:14b",
                "display": "Qwen 2.5 Coder 14B (RECOMMENDED)",
                "disk": "9.0 GB",
                "ram": "12.0 GB",
                "speed": "Expert Precision (15-30 tok/s on GPU)",
                "recommended_for": "Frontier-tier coding benchmarks and large codebase refactoring",
            },
            {
                "id": "llama3.1:8b",
                "display": "Llama 3.1 8B (Meta Flagship)",
                "disk": "4.9 GB",
                "ram": "8.0 GB",
                "speed": "Blazing (40+ tok/s)",
                "recommended_for": "Meta's flagship 8B model with broad knowledge and reasoning",
            },
            {
                "id": "codellama:13b",
                "display": "Code Llama 13B (Meta)",
                "disk": "7.4 GB",
                "ram": "11.0 GB",
                "speed": "Deep Code Expert (15-25 tok/s)",
                "recommended_for": "Meta's dedicated larger code synthesis and debugging model",
            },
            {
                "id": "deepseek-coder-v2:16b",
                "display": "DeepSeek Coder V2 16B (MoE)",
                "disk": "9.5 GB",
                "ram": "14.0 GB",
                "speed": "Specialized Coder (15-25 tok/s)",
                "recommended_for": "Multi-language synthesis and complex algorithm design",
            },
        ],
    },
}


def get_hardware_profile() -> Dict[str, Any]:
    """Generates complete hardware profile and model recommendations."""
    ram_gb = get_total_ram_gb()
    gpus = detect_gpus()
    cores = os.cpu_count() or 4
    has_dedicated_gpu = any(not any(ig in g.lower() for ig in ("intel", "integrated", "standard cpu")) for g in gpus)

    if ram_gb >= 22.0 or (has_dedicated_gpu and ram_gb >= 16.0):
        tier = "high"
    elif ram_gb >= 10.0:
        tier = "medium"
    else:
        tier = "low"

    return {
        "ram_gb": ram_gb,
        "cores": cores,
        "gpus": gpus,
        "tier": tier,
        "recommendations": MODEL_CATALOG[tier]["models"],
        "backends": detect_active_backends(),
    }


if __name__ == "__main__":
    profile = get_hardware_profile()
    print("=" * 60)
    print("OWL HARDWARE DIAGNOSTICS & MODEL RECOMMENDATION")
    print("=" * 60)
    print(f"Total RAM:    {profile['ram_gb']} GB")
    print(f"CPU Cores:    {profile['cores']}")
    print(f"Graphics:     {', '.join(profile['gpus'])}")
    print(f"Hardware Tier:{profile['tier'].upper()}")
    print("\nRecommended Local Models for your Machine:")
    for idx, m in enumerate(profile["recommendations"], 1):
        print(f"  [{idx}] {m['display']}")
        print(f"      Model ID:   {m['id']}")
        print(f"      RAM Needed: {m['ram']}")
        print(f"      Profile:    {m['recommended_for']}")
    print("=" * 60)
