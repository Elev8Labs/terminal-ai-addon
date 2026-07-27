#!/usr/bin/env python3

import os
import json

def get_all_commands():
      commands = set()
      raw_path = os.environ.get("PATH", "")
      folders = raw_path.split(":")
      for folder in folders:
          if not os.path.isdir(folder):
              continue
          try:
              for filename in os.listdir(folder):
                  full_path = os.path.join(folder, filename)
                  if os.access(full_path, os.X_OK) and not os.path.isdir(full_path):
                      commands.add(filename)
          except PermissionError:
              pass
      return sorted(commands)

def main():
      all_commands = get_all_commands()
      print(f"Found {len(all_commands)} commands on your system.")
      db = {}
      for cmd in all_commands:
          db[cmd] = 0
      with open("commands_db.json", "w") as f:
          json.dump(db, f, indent=2)
      print("Database saved to commands_db.json")

if __name__ == "__main__":
      main()
