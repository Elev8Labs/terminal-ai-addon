import subprocess as sp
import shutil
import shlex
import sys
import os

from prompt_toolkit import PromptSession
from prompt_toolkit.history import FileHistory
from prompt_toolkit.styles import Style

from recommendation_engine import FrequencyCompleter, record_command_usage

# Owl Configuration
MODEL_NAME = "elev8labshq/owl"
owl_enabled = True

# Store context
last_command = ""
last_output = ""


def ensure_model():
    """Check if the model exists locally. Pull it if it doesn't."""
    try:
        models = sp.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            check=True
        ).stdout

    except FileNotFoundError:
        print("❌ Ollama is not installed or not in PATH.")
        sys.exit(1)

    except sp.CalledProcessError:
        print("❌ Unable to communicate with Ollama.")
        print("Make sure Ollama is running.")
        sys.exit(1)

    if MODEL_NAME not in models:
        print(f"\n📥 '{MODEL_NAME}' not found locally.")
        print("Downloading model...\n")

        try:
            sp.run(
                ["ollama", "pull", MODEL_NAME],
                check=True
            )
            print("\n✅ Model downloaded successfully!\n")

        except sp.CalledProcessError:
            print(f"\n❌ Failed to download '{MODEL_NAME}'.")
            print("Check your internet connection or model name.")
            sys.exit(1)


def show_welcome():
    status = "ON" if owl_enabled else "OFF"

    print(f"""
=========================================
              🦉 OWL TERMINAL AI
=========================================

Model : {MODEL_NAME}
Status: {status}

Commands:
-----------------------------------------
owl on        Enable AI
owl off       Disable AI
owl status    Show AI status
owl clear     Clear context
cd <dir>      Change directory
exit          Exit Owl

=========================================
""")


def start_ai_assistant():
    global owl_enabled, last_command, last_output

    ensure_model()
    show_welcome()

    history_file = os.path.expanduser("~/.owl_history")
    session = PromptSession(history=FileHistory(history_file))

    style = Style.from_dict({
        "prompt": "ansigreen bold",
    })

    completer = FrequencyCompleter()

    while True:
        try:
            cwd = os.getcwd()
            user_input = session.prompt(
                f"\n$ {cwd} ",
                completer=completer,
                style=style
            ).strip()
        except (KeyboardInterrupt, EOFError):
            break

        if not user_input:
            continue

        # Owl Control Commands
        if user_input.lower() == "owl on":
            owl_enabled = True
            print("🟢 Owl Enabled")
            continue

        if user_input.lower() == "owl off":
            owl_enabled = False
            print("🔴 Owl Disabled")
            continue

        if user_input.lower() == "owl status":
            status = "ON" if owl_enabled else "OFF"
            print(f"🦉 Owl is currently {status}")
            continue

        if user_input.lower() == "owl clear":
            last_command = ""
            last_output = ""
            print("🧹 Owl context cleared.")
            continue

        if user_input.lower() in ["exit", "quit"]:
            break

        # Change Directory
        if user_input.startswith("cd"):
            record_command_usage(user_input)
            try:
                args = shlex.split(user_input)
                if len(args) == 1:
                    os.chdir(os.path.expanduser("~"))
                else:
                    target = user_input[2:].strip().strip('"')
                    os.chdir(os.path.expanduser(target))
                print(os.getcwd())
            except FileNotFoundError:
                print("❌ Directory not found.")
            except Exception as e:
                print(f"❌ {e}")
            continue

        # Command Execution Mode
        record_command_usage(user_input)

        print("\n========== TERMINAL OUTPUT ==========\n")

        try:
            result = sp.run(
                user_input,
                shell=True,
                capture_output=True,
                text=True,
                cwd=os.getcwd()
            )
            output = result.stdout + result.stderr

        except Exception as e:
            output = str(e)

        print(output)

        # Save context
        last_command = user_input
        last_output = output

        if owl_enabled:
            print("\n========== OWL EXPLANATION ==========\n")

            prompt = f"""
Command:
{last_command}

Output:
{last_output}
"""

            sp.run(
                ["ollama", "run", MODEL_NAME],
                input=prompt,
                text=True
            )
        else:
            print("🦉 Owl is OFF. Type 'owl on' to enable the AI copilot.")


if __name__ == "__main__":
    start_ai_assistant()