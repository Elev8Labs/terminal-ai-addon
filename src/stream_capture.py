"""Forward a shell output stream and persist it only while tracking is enabled."""

import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", required=True)
    args = parser.parse_args()
    session = os.path.abspath(args.session)
    tracking_flag = os.path.join(session, "tracking.on")
    output_path = os.path.join(session, "output.log")

    while True:
        chunk = sys.stdin.buffer.read1(8192)
        if not chunk:
            break
        sys.stdout.buffer.write(chunk)
        sys.stdout.buffer.flush()
        if os.path.isfile(tracking_flag):
            try:
                fd = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                try:
                    view = memoryview(chunk)
                    while view:
                        written = os.write(fd, view)
                        view = view[written:]
                finally:
                    os.close(fd)
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
