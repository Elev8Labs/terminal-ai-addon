import os
import sys

# Ensure src directory is in Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from database_builder import build_database, DB_FILE
from ai_assistant import start_ai_assistant


def main():
    # 1. Verify command database exists; build if missing
    if not os.path.exists(DB_FILE):
        print("🔍 Command database missing. Automatically building database...")
        build_database()

    # 2. Start integrated AI Assistant terminal
    start_ai_assistant()


if __name__ == "__main__":
    main()