"""Local RAG & Vector Database Engine for Owl Terminal AI.
Stores and retrieves documentation chunks for newer Python versions (3.12 / 3.13).
Zero external native dependencies: uses SQLite + vector cosine similarity.
"""

import contextlib
import json
import math
import os
import re
import sqlite3
import struct
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import List, Optional, Tuple

from paths import data_dir, is_windows, project_root

DEFAULT_EMBED_URL = os.environ.get("OWL_EMBED_URL", "http://127.0.0.1:1234/v1/embeddings")
DEFAULT_EMBED_MODEL = os.environ.get("OWL_EMBED_MODEL", "text-embedding-nomic-embed-text-v1.5")


@dataclass
class DocChunk:
    chunk_id: str
    version: str
    topic: str
    title: str
    content: str
    url: str
    embedding: Optional[List[float]] = None


def _serialize_vec(vec: List[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def _deserialize_vec(blob: bytes) -> List[float]:
    count = len(blob) // 4
    return list(struct.unpack(f"{count}f", blob))


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    dot = 0.0
    norm1 = 0.0
    norm2 = 0.0
    for a, b in zip(v1, v2):
        dot += a * b
        norm1 += a * a
        norm2 += b * b
    if norm1 <= 0.0 or norm2 <= 0.0:
        return 0.0
    return dot / (math.sqrt(norm1) * math.sqrt(norm2))


class LocalVectorDB:
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_dir = os.path.join(data_dir(), "rag")
            os.makedirs(db_dir, exist_ok=True)
            self.db_path = os.path.join(db_dir, "python_rag.db")
            seed_path = os.path.join(project_root(), "data", "python_rag.db")
            if not os.path.exists(self.db_path) and os.path.exists(seed_path):
                import shutil
                try:
                    shutil.copy2(seed_path, self.db_path)
                except Exception:
                    pass
        else:
            self.db_path = db_path
            parent = os.path.dirname(db_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
        self._init_schema()

    @contextlib.contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self):
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    version TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    url TEXT NOT NULL,
                    embedding BLOB NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_version ON chunks(version)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_topic ON chunks(topic)")
            conn.commit()

    def count(self) -> int:
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM chunks")
            return int(cur.fetchone()[0])

    def insert_chunks(self, chunks: List[DocChunk]):
        with self._conn() as conn:
            for c in chunks:
                if not c.embedding:
                    continue
                blob = _serialize_vec(c.embedding)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO chunks (id, version, topic, title, content, url, embedding)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (c.chunk_id, c.version, c.topic, c.title, c.content, c.url, blob),
                )
            conn.commit()

    def search(
        self,
        query_vec: List[float],
        query_text: str = "",
        top_k: int = 2,
        min_score: float = 0.25,
    ) -> List[Tuple[DocChunk, float]]:
        if not query_vec:
            return []
        
        # Extract keywords for lexical hybrid boosting
        keywords = set()
        if query_text:
            tokens = re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_-]+\b", query_text.lower())
            stopwords = {"python", "import", "from", "the", "and", "for", "with", "exit", "code", "status", "command"}
            keywords = {t for t in tokens if len(t) >= 3 and t not in stopwords}

        results = []
        with self._conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id, version, topic, title, content, url, embedding FROM chunks")
            for row in cur.fetchall():
                emb = _deserialize_vec(row["embedding"])
                score = cosine_similarity(query_vec, emb)

                # Hybrid lexical boost
                if keywords:
                    chunk_text = f"{row['title']} {row['content']}".lower()
                    for kw in keywords:
                        if re.search(rf"\b{re.escape(kw)}\b", chunk_text):
                            score += 0.30

                if score >= min_score:
                    chunk = DocChunk(
                        chunk_id=row["id"],
                        version=row["version"],
                        topic=row["topic"],
                        title=row["title"],
                        content=row["content"],
                        url=row["url"],
                        embedding=None,
                    )
                    results.append((chunk, score))
        results.sort(key=lambda x: x[1], reverse=True)
        return results[:top_k]


class EmbeddingClient:
    def __init__(self, endpoint_url: str = DEFAULT_EMBED_URL, model: str = DEFAULT_EMBED_MODEL):
        self.endpoint_url = endpoint_url
        self.model = model

    def get_embedding(self, text: str) -> Optional[List[float]]:
        cleaned = text.strip()
        if not cleaned:
            return None

        # Embeddings may contain terminal context, so only ever send them to
        # an explicitly local service. Invalid/remote endpoints use the
        # deterministic offline vector below.
        try:
            endpoint = urllib.parse.urlparse(self.endpoint_url)
            local_hosts = {"127.0.0.1", "localhost", "::1"}
            if endpoint.scheme not in {"http", "https"} or endpoint.hostname not in local_hosts:
                return self._lexical_vector(cleaned)
        except (TypeError, ValueError):
            return self._lexical_vector(cleaned)

        body = json.dumps({"model": self.model, "input": cleaned}).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if "data" in data and len(data["data"]) > 0:
                    return data["data"][0].get("embedding")
        except Exception:
            # Fallback to local deterministic lexical vector if server is unreachable
            return self._lexical_vector(cleaned)
        return None

    def _lexical_vector(self, text: str, dim: int = 128) -> List[float]:
        """Deterministic hash-based dense vector representation for offline fallback."""
        vec = [0.0] * dim
        tokens = re.findall(r"\w+", text.lower())
        if not tokens:
            return vec
        for tok in tokens:
            idx = abs(hash(tok)) % dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec


class RAGRetriever:
    def __init__(self, db: Optional[LocalVectorDB] = None, embedder: Optional[EmbeddingClient] = None):
        self.db = db or LocalVectorDB()
        self.embedder = embedder or EmbeddingClient()

    def is_python_relevant(self, text: str) -> bool:
        indicators = [
            r"\bpython\b",
            r"\bpep\s*\d+\b",
            r"\b3\.\d+\b",
            r"\btype(var|alias|param)?\b",
            r"\btyping\b",
            r"\basyncio\b",
            r"\bgc\b",
            r"\btraceback\b",
            r"\bsyntaxerror\b",
            r"\bnameerror\b",
            r"\btypeerror\b",
            r"\battributeerror\b",
            r"\bimport\b",
            r"\bdef\b",
            r"\bclass\b",
            r"\.py\b",
        ]
        lowered = text.lower()
        return any(re.search(pat, lowered) for pat in indicators)

    def retrieve_context(self, query: str, top_k: int = 2) -> str:
        if not self.is_python_relevant(query):
            return ""

        query_vec = self.embedder.get_embedding(query)
        if not query_vec:
            return ""

        matches = self.db.search(query_vec, query_text=query, top_k=top_k)
        if not matches:
            return ""

        lines = ["\n[UP-TO-DATE PYTHON DOCUMENTATION CONTEXT]"]
        for idx, (chunk, score) in enumerate(matches, 1):
            lines.append(f"--- Document [{idx}]: {chunk.title} (Python {chunk.version}) ---")
            lines.append(f"Source: {chunk.url}")
            lines.append(chunk.content.strip())
            lines.append("")
        lines.append("[END DOCUMENTATION CONTEXT]\n")
        return "\n".join(lines)
