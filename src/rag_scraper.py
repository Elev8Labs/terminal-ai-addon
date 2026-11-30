"""Scraper and Ingestion Pipeline for Python 3.12 & 3.13 documentation.
Scrapes official Python documentation, structures semantic chunks, computes embeddings,
and populates the local vector database.
"""

import json
import os
import re
import sys
import urllib.request
from typing import List

from rag_engine import DocChunk, EmbeddingClient, LocalVectorDB

CURATED_PYTHON_CHANGES = [
    DocChunk(
        chunk_id="py312_pep695_type_params",
        version="3.12",
        topic="Type Parameter Syntax (PEP 695)",
        title="PEP 695: Type Parameter Syntax and Generic Classes",
        content=(
            "Python 3.12 introduces a new, cleaner syntax for generic classes and functions (PEP 695). "
            "Instead of importing TypeVar, you can declare type parameters directly: "
            "'def max[T](args: list[T]) -> T: ...' or 'class Stack[T]: ...'. "
            "It also introduces the 'type' statement for creating type aliases: "
            "'type Point = tuple[float, float]' or 'type ListOrSet[T] = list[T] | set[T]'."
        ),
        url="https://docs.python.org/3/whatsnew/3.12.html#pep-695-type-parameter-syntax",
    ),
    DocChunk(
        chunk_id="py312_pep701_fstrings",
        version="3.12",
        topic="Formalized F-Strings (PEP 701)",
        title="PEP 701: Syntactic Formalization of f-strings",
        content=(
            "In Python 3.12, f-strings lift previous syntactic restrictions (PEP 701). "
            "Expressions inside f-strings can now reuse the same quotes as the outer f-string, "
            "e.g., f'{\", \".join([\"a\", \"b\"])}'. "
            "Backslashes and escape sequences (like \\n) are now permitted directly within expressions: "
            "f'Newline: {\\n.join(items)}'. "
            "Comments (#) are also supported inside multi-line f-string expressions."
        ),
        url="https://docs.python.org/3/whatsnew/3.12.html#pep-701-syntactic-formalization-of-f-strings",
    ),
    DocChunk(
        chunk_id="py312_distutils_removal",
        version="3.12",
        topic="Removed Modules: distutils",
        title="Removal of distutils in Python 3.12",
        content=(
            "The deprecated 'distutils' package has been completely removed in Python 3.12. "
            "Projects still importing distutils must migrate to setuptools or standard packaging tools. "
            "If an old setup.py or package throws ModuleNotFoundError: No module named 'distutils', "
            "install setuptools (pip install setuptools) or upgrade the package build backend."
        ),
        url="https://docs.python.org/3/whatsnew/3.12.html#removed",
    ),
    DocChunk(
        chunk_id="py312_pep684_subinterpreters",
        version="3.12",
        topic="Per-Interpreter GIL (PEP 684)",
        title="PEP 684: A Per-Interpreter GIL in CPython",
        content=(
            "Python 3.12 introduces PEP 684: A Per-Interpreter GIL, allowing sub-interpreters "
            "to run concurrently with their own separate Global Interpreter Locks. "
            "Currently accessible via C-API and the internal '_xxsubinterpreters' module, "
            "this lays the foundation for true multi-core CPU parallelism in Python."
        ),
        url="https://docs.python.org/3/whatsnew/3.12.html#pep-684-a-per-interpreter-gil",
    ),
    DocChunk(
        chunk_id="py312_improved_error_messages",
        version="3.12",
        topic="Improved Error Messages & Suggestions",
        title="Python 3.12 Improved Error Messages and NameError Suggestions",
        content=(
            "Python 3.12 significantly improves error diagnostics. "
            "NameError exceptions now offer suggestions for standard library modules if you forgot to import them: "
            "e.g., sys.version without 'import sys' says: 'NameError: name sys is not defined. Did you forget to import sys?'. "
            "SyntaxError pinpointing and incorrect keyword argument suggestions are also enhanced."
        ),
        url="https://docs.python.org/3/whatsnew/3.12.html#improved-error-messages",
    ),
    DocChunk(
        chunk_id="py313_pep703_free_threaded",
        version="3.13",
        topic="Free-threaded CPython (PEP 703 - No GIL)",
        title="PEP 703: Free-threaded CPython (Disabling the GIL)",
        content=(
            "Python 3.13 introduces experimental free-threaded execution (PEP 703). "
            "CPython can be built without the Global Interpreter Lock (--disable-gil). "
            "In this build mode, threads can execute Python bytecode concurrently across multiple CPU cores. "
            "Runtime flag -X gil=0 or PYTHON_GIL=0 allows toggling GIL behavior."
        ),
        url="https://docs.python.org/3/whatsnew/3.13.html#free-threaded-cpython",
    ),
    DocChunk(
        chunk_id="py313_pep744_jit",
        version="3.13",
        topic="Experimental JIT Compiler (PEP 744)",
        title="PEP 744: Basic Copy-and-Patch JIT Compiler in Python 3.13",
        content=(
            "Python 3.13 includes an experimental copy-and-patch JIT compiler. "
            "It transforms Python bytecode into optimized machine code at runtime. "
            "It is enabled at build time with '--enable-experimental-jit'. "
            "Provides initial speedups for numerical and compute-heavy Python loops."
        ),
        url="https://docs.python.org/3/whatsnew/3.13.html#an-experimental-just-in-time-jit-compiler",
    ),
    DocChunk(
        chunk_id="py313_pep594_dead_batteries",
        version="3.13",
        topic="PEP 594: Removal of Dead Batteries from Standard Library",
        title="PEP 594: Removal of Deprecated Legacy Modules in Python 3.13",
        content=(
            "Python 3.13 removes 19 legacy modules that were deprecated in Python 3.11: "
            "'aifc', 'audioop', 'cgi', 'cgitb', 'chunk', 'crypt', 'imghdr', 'mailcap', 'msilib', "
            "'nis', 'nntplib', 'ossaudiodev', 'pipes', 'sndhdr', 'spwd', 'sunau', 'telnetlib', 'uu', 'xdrlib'. "
            "Any script importing 'cgi' or 'cgitb' will now throw ModuleNotFoundError in Python 3.13+; "
            "use modern alternatives like urllib.parse, multipart, or email modules."
        ),
        url="https://docs.python.org/3/whatsnew/3.13.html#pep-594-remove-dead-batteries-from-the-standard-library",
    ),
    DocChunk(
        chunk_id="py313_interactive_repl",
        version="3.13",
        topic="Enhanced Interactive REPL",
        title="Python 3.13 New Interactive REPL (PyPy-derived)",
        content=(
            "Python 3.13 replaces the classic interactive shell with an enhanced, colorized REPL based on PyPy code. "
            "It supports multi-line editing with history navigation, colorized prompts and tracebacks, "
            "interactive help and exit commands without needing parentheses ('help' or 'exit'), "
            "and dedicated paste mode (F3) for pasting large code blocks cleanly."
        ),
        url="https://docs.python.org/3/whatsnew/3.13.html#new-features-interactive-interpreter",
    ),
]


def fetch_live_documentation(version: str = "3.12") -> List[DocChunk]:
    """Attempts to fetch live release notes from docs.python.org."""
    url = f"https://docs.python.org/3/whatsnew/{version}.html"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Owl-Terminal-AI-RAG-Ingestor/1.0"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="replace")
            # Parse key section headers and text
            sections = re.findall(r"<section id=\"([^\"]+)\">\s*<h2>([^<]+)</h2>(.*?)</section>", html, re.DOTALL)
            chunks = []
            for sec_id, title, body in sections[:15]:
                clean_text = re.sub(r"<[^>]+>", " ", body)
                clean_text = " ".join(clean_text.split())
                if len(clean_text) > 100:
                    chunks.append(
                        DocChunk(
                            chunk_id=f"py{version.replace('.', '')}_{sec_id[:30]}",
                            version=version,
                            topic=title.strip(),
                            title=title.strip(),
                            content=clean_text[:1200],
                            url=f"{url}#{sec_id}",
                        )
                    )
            return chunks
    except Exception as exc:
        print(f"Notice: Live web scrape of Python {version} docs deferred ({exc}). Using curated release notes.")
        return []


def run_ingestion(db_path: str = None, versions: list = None, rebuild: bool = False) -> int:
    """Builds and populates the vector database with documentation chunks."""
    target_versions = versions or ["3.12", "3.13"]
    db = LocalVectorDB(db_path)
    if rebuild and os.path.exists(db.db_path):
        try:
            os.remove(db.db_path)
            db = LocalVectorDB(db_path)
            print(f"Rebuilding database from scratch at {db.db_path}...")
        except Exception:
            pass

    embedder = EmbeddingClient()
    all_chunks = list(CURATED_PYTHON_CHANGES)

    for v in target_versions:
        print(f"Scraping live Python {v} documentation from docs.python.org...")
        live_chunks = fetch_live_documentation(v)
        if live_chunks:
            all_chunks.extend(live_chunks)
            print(f"  -> Added {len(live_chunks)} live chunks for Python {v}.")

    print(f"Vectorizing and preparing embeddings for {len(all_chunks)} documentation chunks...")
    for idx, chunk in enumerate(all_chunks, 1):
        emb_text = f"{chunk.title}\n{chunk.topic}\n{chunk.content}"
        chunk.embedding = embedder.get_embedding(emb_text)
        if idx % 5 == 0 or idx == len(all_chunks):
            print(f"  [Embedded {idx}/{len(all_chunks)} chunks]")

    db.insert_chunks(all_chunks)
    count = db.count()
    print(f"\n[Done] Successfully ingested and indexed {count} total chunks in:\n  -> {db.db_path}\n")
    return count


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Owl RAG: Scrape and vectorize modern Python documentation.")
    parser.add_argument("--versions", nargs="+", default=["3.12", "3.13"], help="Python versions to scrape (default: 3.12 3.13)")
    parser.add_argument("--db", default=None, help="Target SQLite vector database path")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild database from scratch")
    args = parser.parse_args()

    count = run_ingestion(db_path=args.db, versions=args.versions, rebuild=args.rebuild)
    sys.exit(0 if count > 0 else 1)
