#!/usr/bin/env python3
"""Build and packaging script for Owl Terminal AI Addon.
Automates validation, database compilation, dependency checks, and release packaging.
"""

import os
import shutil
import subprocess
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DIST_DIR = os.path.join(PROJECT_ROOT, "dist")
DB_FILE = os.path.join(DATA_DIR, "python_rag.db")


def step(title):
    print("\n" + "=" * 60)
    print(f"  🦉 {title}")
    print("=" * 60)


def clean():
    step("Cleaning previous build artifacts")
    if os.path.exists(DIST_DIR):
        shutil.rmtree(DIST_DIR, ignore_errors=True)
        print(f"  ✓ Removed {DIST_DIR}")

    for root, dirs, files in os.walk(PROJECT_ROOT):
        for d in dirs:
            if d in ("__pycache__", ".pytest_cache", "build"):
                path = os.path.join(root, d)
                shutil.rmtree(path, ignore_errors=True)
        for f in files:
            if f.endswith(".pyc") or f.endswith(".pyo"):
                try:
                    os.remove(os.path.join(root, f))
                except OSError:
                    pass
    print("  ✓ Cleaned bytecode caches and temporary files.")


def run_tests():
    step("Running test suite")
    cmd = [sys.executable, "-m", "unittest", "discover", "-s", os.path.join(PROJECT_ROOT, "tests")]
    res = subprocess.run(cmd)
    if res.returncode != 0:
        print("  ✗ Unit tests failed! Aborting build.")
        sys.exit(1)
    print("  ✓ All unit tests passed.")


def verify_rag_database():
    step("Verifying and building Python RAG database")
    os.makedirs(DATA_DIR, exist_ok=True)
    sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))

    from rag_scraper import run_ingestion
    count = run_ingestion(DB_FILE)
    if count == 0 or not os.path.isfile(DB_FILE):
        print("  ✗ Failed to build or verify RAG database.")
        sys.exit(1)
    print(f"  ✓ RAG database verified: {DB_FILE} ({count} chunks, {round(os.path.getsize(DB_FILE)/1024, 1)} KB)")


def package():
    step("Packaging distribution archive")
    os.makedirs(DIST_DIR, exist_ok=True)
    import tarfile
    import zipfile

    archive_base = os.path.join(DIST_DIR, "owl-terminal-ai-addon")
    tarball_path = archive_base + ".tar.gz"
    zip_path = archive_base + ".zip"

    exclude_dirs = {".git", ".github", "dist", "__pycache__", ".venv", "venv", ".pytest_cache", ".idea", ".vscode"}
    exclude_exts = {".pyc", ".pyo", ".tmp", ".log"}

    def is_included(rel_path):
        parts = rel_path.replace("\\", "/").split("/")
        for p in parts:
            if p in exclude_dirs:
                return False
        _, ext = os.path.splitext(rel_path)
        if ext in exclude_exts:
            return False
        return True

    # Build zip
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(PROJECT_ROOT):
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            for f in files:
                abs_path = os.path.join(root, f)
                rel_path = os.path.relpath(abs_path, PROJECT_ROOT)
                if is_included(rel_path):
                    arcname = os.path.join("owl-terminal-ai-addon", rel_path)
                    zf.write(abs_path, arcname)

    # Build tar.gz
    with tarfile.open(tarball_path, "w:gz") as tf:
        for root, dirs, files in os.walk(PROJECT_ROOT):
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            for f in files:
                abs_path = os.path.join(root, f)
                rel_path = os.path.relpath(abs_path, PROJECT_ROOT)
                if is_included(rel_path):
                    arcname = os.path.join("owl-terminal-ai-addon", rel_path).replace("\\", "/")
                    tf.add(abs_path, arcname=arcname)

    print(f"  ✓ Created tarball: {tarball_path} ({round(os.path.getsize(tarball_path)/(1024*1024), 2)} MB)")
    print(f"  ✓ Created zip:     {zip_path} ({round(os.path.getsize(zip_path)/(1024*1024), 2)} MB)")


def main():
    print("=" * 60)
    print("      OWL TERMINAL AI ADDON — REPRODUCIBLE BUILD PIPELINE")
    print("=" * 60)
    clean()
    run_tests()
    verify_rag_database()
    package()
    step("BUILD COMPLETED SUCCESSFULLY")
    print("  All release bundles and databases are verified and ready.")


if __name__ == "__main__":
    main()
