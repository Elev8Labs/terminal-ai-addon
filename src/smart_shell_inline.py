#!/usr/bin/env python3

import json
import subprocess
import os
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.styles import Style

DB_FILE = "commands_db.json"

# ---------- Database handling (unchanged) ----------
def load_db():
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w") as f:
            json.dump({}, f)
        return {}
    with open(DB_FILE, "r") as f:
        return json.load(f)

def save_db(db):
    with open(DB_FILE, "w") as f:
        json.dump(db, f, indent=2)

# ---------- Command execution (handles cd and external commands) ----------
def execute_command(full_command, db):
    if not full_command.strip():
        return True
    parts = full_command.strip().split()
    cmd_name = parts[0]

    # Built-in: cd
    if cmd_name == "cd":
        if len(parts) > 1:
            target = parts[1]
            try:
                os.chdir(os.path.expanduser(target))
            except Exception as e:
                print(f"cd: {e}")
        else:
            os.chdir(os.path.expanduser("~"))
        # Increase frequency for cd
        db[cmd_name] = db.get(cmd_name, 0) + 1
        save_db(db)
        return True

    # Built-in: exit
    elif cmd_name == "exit":
        return False

    # External commands
    else:
        try:
            subprocess.run(full_command, shell=True)
        except KeyboardInterrupt:
            # Catch Ctrl+C and stop the crash
            print("\nCommand interrupted by user (Ctrl+C).")
        except Exception:
            pass
        db[cmd_name] = db.get(cmd_name, 0) + 1
        save_db(db)
        return True

# ---------- The custom autocomplete engine (YOUR prediction system) ----------
class FrequencyCompleter(Completer):
    """
    prompt_toolkit calls get_completions() every time the user types a character.
    We return a list of Completion objects, sorted by usage frequency.
    """
    def __init__(self, db):
        self.db = db

    def get_completions(self, document, complete_event):
        # The text the user has typed before the cursor
        text_before_cursor = document.text_before_cursor.lower()

        # Collect matching commands and their frequencies
        matching = []
        for cmd, count in self.db.items():
            if cmd.startswith(text_before_cursor):
                matching.append((cmd, count))

        # Sort by frequency descending (YOUR prediction logic)
        matching.sort(key=lambda item: item[1], reverse=True)

        # Yield Completion objects for the dropdown
        for cmd, count in matching:
            yield Completion(
                cmd,
                start_position=-len(text_before_cursor),
                display_meta=f"{count}x"   # shows extra info on the right
            )

# ---------- The main loop ----------
def main():
    db = load_db()
    session = PromptSession()

    # A custom style to make the prompt look nice (optional)
    style = Style.from_dict({
        'prompt': 'ansigreen bold',
    })

    print("Welcome to Smart Shell! Type 'exit' to quit.")
    while True:
        try:
            # Show the prompt and get user input, with autocomplete
            user_input = session.prompt(
                [
                    ('class:prompt', f"{os.getcwd().replace(os.path.expanduser('~'), '~')}$ "),
                ],
                completer=FrequencyCompleter(db),
                style=style,
            )
        except KeyboardInterrupt:
            # Ctrl+C pressed – just start a new line
            break
        except EOFError:
            # Ctrl+D pressed – exit
            break

        # Run the command and check if we should continue
        should_continue = execute_command(user_input, db)
        if not should_continue:
            break

    print("Goodbye!")

if __name__ == "__main__":
    main()
