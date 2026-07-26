# 🦉 Owl — Local AI Terminal Copilot

> **Learn Linux without leaving the terminal.**

Owl is a lightweight, local AI copilot that explains Linux commands and their outputs in simple language. It runs entirely on your machine using Ollama, helping users learn Linux directly from the terminal without relying on cloud services or constantly searching the web.

---

## Why Owl?

AI copilots exist for coding, writing, and web search—but not for the Linux terminal, where many beginners struggle to understand commands and outputs.

Owl bridges this gap by:

* Executing Linux commands normally.
* Reading the generated output.
* Explaining both the command and its result in language suited to the user's experience.

The long-term vision is to support three learning levels:

* **Beginner:** Simple, jargon-free explanations.
* **Intermediate:** Concise explanations with relevant technical terms.
* **Advanced:** Analysis of complex outputs from tools like Nmap, Wireshark, logs, and other utilities.

**Version 1** focuses on beginner-friendly explanations for common Linux commands and outputs.

---

## Features

* 🖥️ Local-first (powered by Ollama)
* 🔒 Privacy-friendly
* ⚡ Lightweight and optimized for low-resource systems
* 📖 Explains Linux commands and outputs
* 💬 Supports follow-up questions using previous command context
* 🧠 Automatic command detection
* 🚫 Never executes commands autonomously

---

## How It Works

```text
User Input
     │
     ▼
Command?
 ┌───┴────┐
 │        │
Yes      No
 │        │
Execute   AI Chat
 │        │
Capture Output
 │
 ▼
Build Prompt
 │
 ▼
Ollama
 │
 ▼
Explanation
```

---

## Installation

### Requirements

* Python 3
* Ollama

Clone the repository and run:

```bash
python owl.py
```

On startup, Owl automatically checks whether the required model is available. If it's missing, it downloads it automatically.

---

## Owl Commands

| Command         | Description                    |
| --------------- | ------------------------------ |
| `owl on`        | Enable Owl                     |
| `owl off`       | Disable Owl                    |
| `owl status`    | Show current status            |
| `owl clear`     | Clear previous command context |
| `exit` / `quit` | Close Owl                      |

---

## Command vs AI Conversation

Owl distinguishes Linux commands from AI conversations by checking whether the first word is a valid executable.

For this reason, Version 1 works best with complete natural-language questions.

❌ Instead of:

```text
Explain IP
```

✅ Write:

```text
Can you explain what an IP address is and how it works?
```

Future versions will improve this detection, allowing shorter and more natural prompts.

---

## Roadmap

* Advanced output analysis
* Log analysis
* Multi-terminal awareness
* Windows & macOS support

---

## License

This project is open source and welcomes contributions from the community.

