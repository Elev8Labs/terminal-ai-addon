#!/usr/bin/env python3
"""Remove only the host changes the installer recorded, after confirmation."""

import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from paths import config_dir, config_path, data_dir, env_script_path, is_windows, load_config
try:
    from terminal_ai_bridge import format_solution
except ImportError:
    def format_solution(_category, issue, detail=""):
        return f"{issue}\nMinimal fix: {detail}" if detail else issue

MARKER_BEGIN = "# >>> owl-terminal-ai >>>"
MARKER_END = "# <<< owl-terminal-ai <<<"
PS_MARKER_BEGIN = "# >>> owl-terminal-ai >>>"
PS_MARKER_END = "# <<< owl-terminal-ai <<<"


def ask(title, default=False):
    suffix = " [Y/n] " if default else " [y/N] "
    while True:
        try:
            raw = input(f"{title}{suffix}").strip().lower()
        except EOFError:
            return False
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer yes or no.")


def strip_marked_block(text):
    """Try both Unix and PowerShell markers."""
    # Try Unix markers first
    start = text.find(MARKER_BEGIN)
    stop = text.find(MARKER_END)
    if start != -1 and stop != -1 and stop >= start:
        stop += len(MARKER_END)
        if stop < len(text) and text[stop] == "\n":
            stop += 1
        before = text[:start].rstrip("\n")
        after = text[stop:]
        if before and after:
            return before + "\n" + after, True
        return (before + after), True

    # Try PowerShell markers
    start = text.find(PS_MARKER_BEGIN)
    stop = text.find(PS_MARKER_END)
    if start != -1 and stop != -1 and stop >= start:
        stop += len(PS_MARKER_END)
        if stop < len(text) and text[stop] == "\n":
            stop += 1
        before = text[:start].rstrip("\n")
        after = text[stop:]
        if before and after:
            return before + "\n" + after, True
        return (before + after), True

    return text, False


def main():
    print("=" * 60)
    print("Owl Uninstaller")
    print("=" * 60)
    print()
    print("This will remove Owl's changes from your system.")
    print("The project folder itself will NOT be deleted.")
    print()

    cfg = load_config()
    if not cfg:
        print("No install record was found at", config_path())
        print("This may mean Owl was never installed, or the config was deleted.")
        print()
        if not ask("Continue with manual cleanup?", default=False):
            return 1

    modified = list(cfg.get("modified") or [])
    if not modified:
        print("No recorded changes to remove.")
    else:
        print("The following changes were recorded during installation:")
        print("-" * 60)
        for item in modified:
            kind = item.get("kind")
            path = item.get("path")
            if kind == "dir":
                print(f"  Directory: {path}")
            elif kind == "file":
                print(f"  File: {path}")
            elif kind == "venv":
                print(f"  Virtual environment: {path}")
            elif kind == "shell_rc":
                action = "Created" if item.get("created") else "Modified"
                print(f"  {action} shell config: {path}")
        print()

    print("You will be asked to confirm each removal.")
    print()

    for item in modified:
        path = item.get("path")
        kind = item.get("kind")
        if not path:
            continue
        if kind == "shell_rc" and os.path.isfile(path):
            if not ask(f"Remove the Owl block from {path}?", default=True):
                print("  Skipped:", path)
                continue
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    text = handle.read()
                text, changed = strip_marked_block(text)
                if changed:
                    if item.get("created") and not text.strip():
                        if ask(f"{path} was created by Owl and is now empty. Delete the file?", default=True):
                            os.remove(path)
                            print("  Deleted:", path)
                        else:
                            with open(path, "w", encoding="utf-8") as handle:
                                handle.write(text)
                            print("  Cleaned:", path)
                    else:
                        with open(path, "w", encoding="utf-8") as handle:
                            handle.write(text)
                        print("  Updated:", path)
                else:
                    print("  No Owl marker found in:", path)
            except Exception as e:
                print(f"  ✗ Failed to update {path}: {e}")
        elif kind == "venv" and os.path.isdir(path):
            if ask(f"Delete virtualenv {path}?", default=True):
                try:
                    shutil.rmtree(path, ignore_errors=True)
                    print("  Removed:", path)
                except Exception as e:
                    print(f"  ✗ Failed to remove {path}: {e}")
            else:
                print("  Skipped:", path)
        elif kind == "file" and os.path.isfile(path):
            if ask(f"Delete {path}?", default=True):
                try:
                    os.remove(path)
                    print("  Removed:", path)
                except Exception as e:
                    print(f"  ✗ Failed to remove {path}: {e}")
            else:
                print("  Skipped:", path)

    env_path = env_script_path()
    if os.path.isfile(env_path) and ask(f"Delete {env_path}?", default=True):
        try:
            os.remove(env_path)
            print("  Removed:", env_path)
        except Exception as e:
            print(f"  ✗ Failed to remove {env_path}: {e}")

    d_dir = data_dir()
    if os.path.isdir(d_dir) and ask(f"Delete Owl data directory {d_dir}?", default=True):
        try:
            shutil.rmtree(d_dir, ignore_errors=True)
            print("  Removed:", d_dir)
        except Exception as e:
            print(f"  ✗ Failed to remove {d_dir}: {e}")

    c_dir = config_dir()
    if os.path.isdir(c_dir) and ask(f"Delete Owl config directory {c_dir}?", default=True):
        try:
            shutil.rmtree(c_dir, ignore_errors=True)
            print("  Removed:", c_dir)
        except Exception as e:
            print(f"  ✗ Failed to remove {c_dir}: {e}")

    print()
    print("=" * 60)
    print("Uninstall finished.")
    print("=" * 60)
    print()
    print("The project folder was not deleted.")
    print("You can manually delete it if you wish.")
    print()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nUninstall cancelled.")
        raise SystemExit(1)
