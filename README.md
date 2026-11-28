# Owl

<div align="center">

🦉 **Owl Terminal Copilot**

*A local, privacy-focused terminal AI assistant*

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)

</div>

---

Owl is a local terminal copilot that watches your commands and provides AI assistance through a separate window. Type `owl` in your shell to start watching that session. Type `exit` to stop Owl and leave the shell, or `owl stop` to stop Owl and keep the shell.

Owl talks only to a **local** [Ollama](https://ollama.com) server at `127.0.0.1`. It is designed to run offline. Terminal history is not sent to the internet.

## 🌟 Features

- **Privacy-First**: All data stays local. No telemetry, no remote APIs, no cloud services
- **Offline-Ready**: Works entirely offline after initial setup
- **Context-Aware**: Remembers your session command history for better assistance
- **Cross-Platform**: Works on Linux (bash/zsh) and Windows (PowerShell)
- **Permission-Based**: Asks for consent before making any system changes
- **Clean Uninstall**: Easy removal of all changes with confirmation

## 📋 Table of Contents

- [Requirements](#requirements)
- [Quick Start](#quick-start-automated-one-click-setup)
- [Architecture & Command Documentation](DOCUMENTATION.md)
- [Build & Packaging Guide](BUILD.md)
- [Audit & Security Log](CHANGES_AND_AUDIT.md)
- [Installation Details](#installation-details)
- [Usage](#usage)
- [Manual Usage](#manual-usage-without-shell-integration)
- [Uninstall](#uninstall)
- [Privacy](#privacy)
- [Security](#security)
- [Contributing](#contributing)
- [License](#license)

## Requirements

- Linux (bash or zsh) or Windows (PowerShell)
- Python 3.9+ with Tk support (`python3-tk` on Debian/Ubuntu)
- [Ollama](https://ollama.com) installed and running locally
- The model `elev8labshq/owl` already present, **or** permission during install to pull it

## Quick Start (Automated One-Click Setup)

Owl now includes an automated hardware-aware setup assistant with self-diagnostics.

1. **Clone the repository:**
   ```bash
   git clone https://github.com/swarnendusahu10-dotcom/Terminal_ai.git
   cd Terminal_ai
   ```

2. **Run the One-Click Setup:**
   * **Windows (PowerShell):**
     ```powershell
     .\setup.ps1
     ```
   * **Linux / macOS (Bash / Zsh):**
     ```bash
     chmod +x setup.sh
     ./setup.sh
     ```
   * **Direct Python:**
     ```bash
     python setup.py
     ```

### What Setup Does Automatically
- **Detects Hardware & Recommends Models**: Scans RAM, CPU cores, and GPU (NVIDIA/AMD/Apple Silicon) and presents the optimal coding models for your machine.
- **Connects to Local Backends**: Seamlessly detects running instances of LM Studio (port `1234`) or Ollama (port `11434`).
- **Pre-Indexed RAG Vector Store**: Comes pre-packaged with `data/python_rag.db` covering Python 3.12/3.13 PEPs, deprecations, and syntax changes.
- **Automated Self-Diagnostics**: Executes an end-to-end dry test of the AI connection, RAG retrieval, and guardrails before completing.

## Installation Details

The installer performs prerequisite checks and asks for permission **before** making any changes to your system:

### Prerequisite Checks
- Python version (requires 3.9+)
- Tkinter support (required for the GUI)
- Ollama installation

### Permissions Requested

The installer will ask, one by one, whether Owl may:

1. **Create config directory** - Stores your permission choices and Python path (no command history)
2. **Create data directory** - Optional local command-name statistics
3. **Create Python virtual environment** - Keeps Owl's packages isolated from system Python
4. **Install Python packages** - Installs Pillow via pip (requires network unless cached)
5. **Add owl command to shell** - Modifies your shell startup file (.bashrc, .zshrc, or PowerShell profile)
6. **Set PowerShell execution policy** (Windows only) - If scripts are blocked
7. **Capture terminal activity** - Required: captures commands, cwd, and output while Owl runs
8. **Access local Ollama** - Required: talks to 127.0.0.1 only for AI responses
9. **Download the model** - Optional: runs `ollama pull` if model is missing (uses network)
10. **Scan PATH for commands** - Optional: builds local command database for suggestions

### What Gets Changed

- Config directory: `~/.config/owl/` (Linux) or `%APPDATA%\owl\` (Windows)
- Data directory: `~/.local/share/owl/` (Linux) or `%LOCALAPPDATA%\owl\` (Windows)
- Shell config: Adds a marked block to your shell startup file
- Virtual environment: Created in the data directory (if allowed)

### Refusing Permissions

You can refuse any step - it will be skipped. However:
- **Terminal capture** and **local Ollama access** are **required** for Owl to start
- Shell integration is optional but recommended for convenience
- If you refuse shell integration, you can still use Owl manually (see below)

### After Installation

Reload your shell (or open a new terminal), then:

```text
owl
```

To stop Owl:
- `owl stop` - Closes Owl, keeps the shell running
- `exit` - Closes Owl and exits the shell

## Manual Usage (Without Shell Integration)

If you skipped shell integration during installation, you can still use Owl manually:

**Linux:**
```bash
source ~/.config/owl/env.sh
source /path/to/owl/shell/owl_init.sh
owl
```

**Windows PowerShell:**
```powershell
. $env:APPDATA\owl\env.ps1
. C:\path\to\owl\shell\owl.ps1
owl
```

## Uninstall

To remove Owl from your system:

```bash
python3 uninstall.py
```

On Windows:

```powershell
python uninstall.py
```

The uninstaller will:
- Show you all changes made during installation
- Ask for confirmation before removing each item
- Remove shell integration blocks from your config files
- Delete created directories and files
- Leave the project folder intact (you can delete it manually if desired)

## Privacy

- No accounts, telemetry, or remote APIs.
- Chat goes only to `http://127.0.0.1:11434`. HTTP proxies are ignored for that traffic so a proxy cannot see your commands.
- Session logs live in a private temp folder (mode `700` on Unix) and are deleted when Owl stops.
- Command-name stats, if you allowed them, stay in your user data directory and are gitignored.
- The installer never writes your home path into files that belong in git.

Do not commit `data/*.json`, session logs, or `~/.config/owl`.

## Offline Model

If you refused model download during install, or need to install it later:

```bash
ollama pull elev8labshq/owl
```

This command uses the network. After the model is local, Owl does not need the internet.

## Usage

Once Owl is installed and your shell is reloaded:

1. Start Owl:
   ```bash
   owl
   ```

2. A new window will open showing the AI interface
3. Run commands in your terminal as normal
4. Owl will automatically capture commands and provide context-aware responses
5. Ask questions directly in the Owl window
6. Update Owl anytime (safe, conflict-free auto-sync):
   ```bash
   owl update
   ```
7. Stop Owl:
   - `owl stop` - Closes Owl, keeps your shell running
   - `exit` - Closes Owl and exits the shell

## Seamless Conflict-Free Updates

When you run `owl update` or `git pull --rebase origin main`:
- **Zero Merge Conflicts**: Active mutable databases and dynamic runtime data are kept in the OS user directory (`%LOCALAPPDATA%\owl\rag` on Windows, `~/.local/share/owl/rag` on Linux), so the git working copy stays 100% pristine.
- **Auto-Stash & Rebase**: `owl update` automatically shelves any local customizations and rebases cleanly against upstream `main`.

## Privacy

Owl is designed with privacy as a core principle:

- **No accounts**: No sign-up, no authentication required
- **No telemetry**: No usage statistics or analytics are collected
- **Local-only**: All data stays on your machine
- **Session isolation**: Session logs are stored in private temp directories (mode 700)
- **Auto-cleanup**: Session logs are deleted when Owl stops
- **Proxy bypass**: HTTP proxy settings are ignored for local Ollama traffic
- **Transparent**: All data flows are clearly documented

**What is NOT sent anywhere:**
- Terminal command history
- Command output
- Working directory
- User questions
- AI responses

**What IS sent locally:**
- Context (commands, output) to local Ollama at 127.0.0.1 only
- This never leaves your machine

## Security

For detailed security information, see [SECURITY.md](SECURITY.md).

Key security features:
- Local-only operation (127.0.0.1 only)
- Restricted file permissions (mode 600/700)
- No remote code execution
- No arbitrary command execution from AI
- Clear permission model
- Easy uninstall with full cleanup

For security vulnerability reporting, please follow the guidelines in [SECURITY.md](SECURITY.md).

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

- Fork the repository
- Create a feature branch
- Make your changes
- Submit a pull request

Please follow the code of conduct outlined in [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- Built with [Ollama](https://ollama.com) for local LLM inference
- Uses the [elev8labshq/owl](https://ollama.com/library/owl) model
- GUI built with Python Tkinter
- Inspired by the need for privacy-preserving AI assistants

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for a history of changes.

## Support

- 📖 [Documentation](README.md)
- 🐛 [Report Issues](https://github.com/yourusername/owl/issues)
- 💬 [Discussions](https://github.com/yourusername/owl/discussions)
- 🔒 [Security Policy](SECURITY.md)
