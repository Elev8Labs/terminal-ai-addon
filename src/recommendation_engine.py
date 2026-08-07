import json
import os
import subprocess
import sys

def ensure_prompt_toolkit():
    try:
        from prompt_toolkit.completion import Completer, Completion
    except ImportError:
        print("[INFO] prompt_toolkit not found.")
        print("[INFO] Installing prompt_toolkit...")
        subprocess.check_call([
            sys.executable,
            "-m",
            "pip",
            "install",
            "prompt_toolkit"
        ])

ensure_prompt_toolkit()
from prompt_toolkit.completion import Completer, Completion


IS_WINDOWS = os.name == "nt"

DB_NAME = "windows_commands_db.json" if IS_WINDOWS else "linux_commands_db.json"
PROMPT_SYMBOL = ">" if IS_WINDOWS else "$"

# Always resolve path relative to project root
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = os.path.join(BASE_DIR, "data")

# Create the data folder automatically if it doesn't exist
os.makedirs(DATA_DIR, exist_ok=True)

DB_FILE = os.path.join(DATA_DIR, DB_NAME)


def load_db():
    if not os.path.exists(DB_FILE):
        return {}

    try:
        with open(DB_FILE, "r") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_db(db):
    try:
        with open(DB_FILE, "w") as f:
            json.dump(db, f, indent=2)
    except Exception as e:
        print(f"⚠️ Could not save database: {e}")


def record_command_usage(command_text, db=None):
    if db is None:
        db = load_db()

    parts = command_text.strip().split()
    if parts:
        cmd_name = parts[0].lower()
        db[cmd_name] = db.get(cmd_name, 0) + 1
        save_db(db)
    return db


class FrequencyCompleter(Completer):

    def get_completions(self, document, complete_event):
        db = load_db()

        text_before_cursor = document.text_before_cursor.lower()

        # Match prefix against database commands
        matching = []
        for cmd, count in db.items():
            if cmd.startswith(text_before_cursor):
                matching.append((cmd, count))

        # Sort by frequency descending, then alphabetically ascending
        matching.sort(key=lambda item: (-item[1], item[0]))

        for cmd, count in matching:
            yield Completion(
                cmd,
                start_position=-len(text_before_cursor),
                display_meta=f"{count}x",
            )