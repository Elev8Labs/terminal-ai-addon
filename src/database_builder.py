import json
import os

from consent import allowed
from paths import command_db_path, data_dir, is_windows


def get_all_commands():
    commands = set()
    raw_path = os.environ.get("PATH", "")
    folders = raw_path.split(os.pathsep)

    for folder in folders:
        if not os.path.isdir(folder):
            continue
        try:
            for filename in os.listdir(folder):
                full_path = os.path.join(folder, filename)
                if is_windows():
                    if os.path.isfile(full_path):
                        name, ext = os.path.splitext(filename)
                        if ext.lower() in [".exe", ".cmd", ".bat", ".com"]:
                            commands.add(name.lower())
                else:
                    if os.path.isfile(full_path) and os.access(full_path, os.X_OK):
                        commands.add(filename)
        except (PermissionError, FileNotFoundError, OSError):
            continue

    return sorted(commands)


def build_database():
    if not allowed("scan_path_commands") or not allowed("data_dir"):
        print("PATH scan was not granted. Skipping command database.")
        return

    all_commands = get_all_commands()
    print(f"Found {len(all_commands)} command names on PATH.")

    existing = {}
    path = command_db_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
                if isinstance(loaded, dict):
                    existing = loaded
        except (OSError, json.JSONDecodeError):
            existing = {}

    db = {cmd: int(existing.get(cmd, 0) or 0) for cmd in all_commands}
    os.makedirs(data_dir(), mode=0o700, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(db, handle, indent=2)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    print(f"Local command names saved to {path}")


def main():
    build_database()


if __name__ == "__main__":
    main()
