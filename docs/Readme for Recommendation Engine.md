# Elev8Labs Recommendation Engine

A smart command-line assistant that **predicts and suggests commands as you type**, learning from your habits without any AI.  
Just like VS Code autocomplete or Google Suggest, but for your terminal.

## What it does

- Shows a **dropdown menu** of commands as you type (inline, without taking over the screen).
- The more you use a command, the **higher it ranks** in the suggestions.
- Works on **Linux** and **Windows**.
- Remembers your most-used commands across sessions using a simple JSON file.

## Features

- 🚀 Real-time command suggestions (frequency-based).
- 💡 No AI, no internet – purely local, purely frequency-based.
- 🖥️ Cross-platform: runs on Linux (Bash) and Windows (CMD / PowerShell).
- 📁 Built-in `cd` support (directory changes work correctly).
- ✋ Graceful `Ctrl+C` handling (stop long-running commands without crashing).
- 📊 Persistent frequency database (`linux_commands_db.json` / `windows_commands_db.json`).

## Requirements

- **Python 3.7+**
- **pip** (Python package installer)
- **prompt_toolkit** (install via `pip`)

## Installation & Setup

### 1. Clone or download the repository

```bash
git clone https://github.com/Elev8Labs/terminal-ai-addon.git
cd terminal-ai-addon
```

### 2. Download the prompt_toolkit

```bash
pip install prompt_toolkit
```

### 3. Build the command database

Run `main.py` to extract all available Linux commands or windows commands from your terminal and save them to the JSON database and start the terminal

> **Note:** To stop a long-running command (such as `ping`), simply press **Ctrl+C**.
