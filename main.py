import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from sidecar import run_sidecar


def main():
    parser = argparse.ArgumentParser(description="Owl Terminal AI sidecar window")
    parser.add_argument("--session", required=True, help="Session directory shared with the shell hook")
    parser.add_argument("--shell-pid", required=True, type=int, help="PID of the watched bash shell")
    args = parser.parse_args()
    run_sidecar(args.session, args.shell_pid)


if __name__ == "__main__":
    main()
