import os
import json

IS_WINDOWS = os.name == "nt"
DB_NAME = "windows_commands_db.json" if IS_WINDOWS else "linux_commands_db.json"

# Resolve DB path to project root folder
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = os.path.join(BASE_DIR, "data")

# Create the data folder automatically if it doesn't exist
os.makedirs(DATA_DIR, exist_ok=True)

DB_FILE = os.path.join(DATA_DIR, DB_NAME)


def get_all_commands():
    commands = set()

    # Get all folders in PATH
    raw_path = os.environ.get("PATH", "")
    folders = raw_path.split(os.pathsep)

    for folder in folders:
        if not os.path.isdir(folder):
            continue

        try:
            for filename in os.listdir(folder):
                full_path = os.path.join(folder, filename)

                if os.name == "nt":
                    # Windows: Include executable files
                    if os.path.isfile(full_path):
                        name, ext = os.path.splitext(filename)
                        if ext.lower() in [".exe", ".cmd", ".bat", ".com"]:
                            commands.add(name.lower())
                else:
                    # Linux/macOS: Include executable files
                    if os.path.isfile(full_path) and os.access(full_path, os.X_OK):
                        commands.add(filename)

        except (PermissionError, FileNotFoundError):
            continue

    return sorted(commands)


def build_database():
    all_commands = get_all_commands()

    print(f"Found {len(all_commands)} commands on your system.")

    db = {cmd: 0 for cmd in all_commands}

    with open(DB_FILE, "w") as f:
        json.dump(db, f, indent=2)

    print(f"Database saved to {DB_FILE}")


def main():
    build_database()


if __name__ == "__main__":
    main()