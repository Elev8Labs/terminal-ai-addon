import json
import os

from consent import allowed
from paths import command_db_path, data_dir


def load_db():
    if not allowed("data_dir"):
        return {}
    path = command_db_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
            return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_db(db):
    if not allowed("data_dir"):
        return
    os.makedirs(data_dir(), mode=0o700, exist_ok=True)
    path = command_db_path()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(db, handle, indent=2)
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except OSError:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def record_command_usage(command_text, db=None):
    if not allowed("data_dir"):
        return {}
    if db is None:
        db = load_db()

    parts = command_text.strip().split()
    if parts:
        cmd_name = parts[0].lower()
        db[cmd_name] = db.get(cmd_name, 0) + 1
        save_db(db)
    return db
