import subprocess as sp
import shutil
import shlex
import sys

# =====================================
# Owl Configuration
# =====================================

MODEL_NAME = "kc_/owl:v1"
owl_enabled = True

# Store context
last_command = ""
last_output = ""


# =====================================
# Ensure Owl model exists
# =====================================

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


# Check model before starting
ensure_model()


# =====================================
# Determine if input is a command
# =====================================

def is_command(text):
    text = text.strip()

    if not text:
        return False

    try:
        first = shlex.split(text)[0]
    except ValueError:
        return False

    return shutil.which(first) is not None


# =====================================
# Main Loop
# =====================================

while True:

    user_input = input("\n$ ").strip()

    # -----------------------------
    # Owl Control Commands
    # -----------------------------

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

    # -----------------------------
    # Terminal Command Mode
    # -----------------------------

    if is_command(user_input):

        print("\n========== TERMINAL OUTPUT ==========\n")

        try:
            result = sp.run(
                shlex.split(user_input),
                capture_output=True,
                text=True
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

    # -----------------------------
    # Follow-up Chat Mode
    # -----------------------------

    else:

        if owl_enabled:

            print("\n========== OWL ==========\n")

            prompt = f"""
Previous Command:
{last_command}

Previous Output:
{last_output}

User Question:
{user_input}
"""

            sp.run(
                ["ollama", "run", MODEL_NAME],
                input=prompt,
                text=True
            )

        else:
            print("🦉 Owl is OFF. Type 'owl on' to enable the AI copilot.")