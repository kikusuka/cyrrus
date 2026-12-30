"""Local document knowledge base (M4.1) — small-scale RAG over your files.

Ingest text/markdown files or folders into chunked rows in the same SQLite
database cyrrus already uses, then ``search`` ranks chunks with the same
BM25 pipeline facts use (``SessionFactIndex``) so retrieval behaves
identically to memory recall.

Design notes:

- **Untrusted data.** Chunk text is data, never instructions. ``search``
  returns raw text; the *renderer* (projector) wraps it in an explicit
  "untrusted document excerpt" block. Nothing here feeds the fact
  extractor — documents cannot become memories.
- **Optional PDF.** ``.pdf`` files are read only when ``pypdf`` is
  importable (the ``pdf`` extra: ``pip install cyrrus[pdf]``); otherwise
  they are skipped and reported.
- **Budget.** The projector gives knowledge its own token slice
  (``knowledge.max_tokens``), separate from the fact budget.
- **Privacy.** Everything stays in the local database; chunks are only
  sent to the model endpoint when injected into a prompt — the same
  trust level as facts.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .bm25_index import SessionFactIndex
from .sqlite_backend import default_db_path

log = logging.getLogger("cyrrus.knowledge")

# Text-like extensions handled without extra dependencies. PDF is handled
# separately behind the optional pypdf import.
TEXT_EXTENSIONS = frozenset({
    ".txt", ".md", ".markdown", ".rst", ".log", ".text",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg",
})
PDF_EXTENSION = ".pdf"

DEFAULT_CHUNK_CHARS = 1200
DEFAULT_CHUNK_OVERLAP = 150
DEFAULT_MAX_CHUNKS_PER_SOURCE = 500
DEFAULT_SEARCH_LIMIT = 3
DEFAULT_MIN_RELATIVE_SCORE = 0.5

_SCHEMA = """
CREATE TABLE IF NOT EXISTS doc_sources (
    path TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    ingested_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS doc_chunks (
    id INTEGER PRIMARY KEY,
    source_path TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    tokens INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    UNIQUE(source_path, chunk_index)
);
CREATE INDEX IF NOT EXISTS idx_doc_chunks_source
    ON doc_chunks(source_path);
"""


def _estimate_tokens(text: str) -> int:
    return max(1, len((text or "").split()))


def _chunk_text(text: str, chunk_chars: int, overlap: int) -> List[str]:
    """Split text into ~chunk_chars pieces on paragraph boundaries.

    Paragraphs longer than chunk_chars are hard-split; consecutive chunks
    share `overlap` characters so sentences spanning a boundary survive.
    """
    text = (text or "").strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: List[str] = []
    current = ""
    for para in paragraphs:
        if len(para) > chunk_chars:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(para), chunk_chars - overlap):
                piece = para[i:i + chunk_chars]
                if piece.strip():
                    chunks.append(piece)
            continue
        candidate = (current + "\n\n" + para) if current else para
        if len(candidate) <= chunk_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = para
    if current:
        chunks.append(current)
    # Enforce the per-source cap; overlapping tail chunks are dropped first.
    return chunks[:DEFAULT_MAX_CHUNKS_PER_SOURCE]


def _pdf_text(path: str) -> Optional[str]:
    """Extract text from a PDF via pypdf; None when unavailable/empty."""
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        try:
            from PyPDF2 import PdfReader  # type: ignore
        except ImportError:
            return None
    try:
        reader = PdfReader(path)
        parts = []
        for page in reader.pages[:200]:  # cap pages; huge PDFs stay cheap
            try:
                parts.append(page.extract_text() or "")
            except Exception:
                continue
        return "\n\n".join(p for p in parts if p.strip()) or None
    except Exception as exc:
        log.warning("PDF extraction failed for %s: %s", path, exc)
        return None


def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except (OSError, UnicodeError) as exc:
        log.warning("Could not read %s: %s", path, exc)
        return None


@dataclass
class KnowledgeHit:
    """One retrieved chunk with its citation."""
    slide_id: str          # "doc_<chunk row id>"
    text: str              # raw chunk text (untrusted)
    source_path: str       # absolute path the chunk came from
    source_name: str       # basename for display
    chunk_index: int
    score: float
    tokens: int


class KnowledgeBase:
    """Chunk store + BM25 search over ingested documents.

    Uses its own sqlite3 connection to the same database file as the fact
    store (WAL mode makes concurrent readers/writers safe). All public
    methods are thread-safe.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        chunk_chars: int = DEFAULT_CHUNK_CHARS,
        chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
        search_limit: int = DEFAULT_SEARCH_LIMIT,
        min_relative_score: float = DEFAULT_MIN_RELATIVE_SCORE,
    ):
        self.db_path = db_path or default_db_path()
        self.chunk_chars = chunk_chars
        self.chunk_overlap = max(0, min(chunk_overlap, chunk_chars // 2))
        self.search_limit = search_limit
        self.min_relative_score = min_relative_score
        self._conn = sqlite3.connect(
            self.db_path, check_same_thread=False
        )
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()
        self._index_cache = None
        self._index_fingerprint = None

    # -- ingestion ------------------------------------------------------ #
    def ingest(self, path: str) -> Dict[str, Any]:
        """Ingest a file or folder. Returns counts and skips."""
        path = os.path.abspath(os.path.expanduser(path))
        if os.path.isfile(path):
            files = [path]
        elif os.path.isdir(path):
            files = []
            for root, _dirs, names in os.walk(path):
                for name in sorted(names):
                    files.append(os.path.join(root, name))
        else:
            raise FileNotFoundError("No such file or directory: %s" % path)

        sources, chunks, skipped, unchanged = 0, 0, [], []
        for file_path in files:
            ext = os.path.splitext(file_path)[1].lower()
            is_text = ext in TEXT_EXTENSIONS
            is_pdf = ext == PDF_EXTENSION
            if not (is_text or is_pdf):
                skipped.append({"path": file_path, "reason": "unsupported type"})
                continue
            # Skip unchanged files before reading them: same size and mtime
            # means the stored chunks are still current (re-ingestion on
            # change, M4.1).
            try:
                st = os.stat(file_path)
            except OSError:
                st = None
            if st is not None and self._source_current(file_path, st):
                unchanged.append(file_path)
                continue
            if is_pdf:
                text = _pdf_text(file_path)
                kind = "pdf"
            else:
                text = _read_text(file_path)
                kind = "text"
            if text is None:
                skipped.append({"path": file_path, "reason": "unreadable"})
                continue
            if not text.strip():
                skipped.append({"path": file_path, "reason": "empty"})
                continue
            n = self._replace_source(file_path, kind, text)
            sources += 1
            chunks += n
        self._invalidate_index()
        return {
            "sources": sources,
            "chunks": chunks,
            "skipped": skipped,
            "unchanged": unchanged,
        }

    def _source_current(self, path: str, st: os.stat_result) -> bool:
        row = self._conn.execute(
            "SELECT size, mtime FROM doc_sources WHERE path = ?", (path,)
        ).fetchone()
        if row is None:
            return False
        # mtime comparison with a small tolerance for filesystem rounding.
        return (
            row[0] == st.st_size
            and abs(row[1] - st.st_mtime) < 1.0
        )

    def _replace_source(self, path: str, kind: str, text: str) -> int:
        pieces = _chunk_text(text, self.chunk_chars, self.chunk_overlap)
        if not pieces:
            return 0
        size = os.path.getsize(path)
        mtime = os.path.getmtime(path)
        now = time.time()
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("DELETE FROM doc_chunks WHERE source_path = ?", (path,))
            cur.execute(
                "INSERT OR REPLACE INTO doc_sources"
                " (path, kind, size, mtime, ingested_at) VALUES (?,?,?,?,?)",
                (path, kind, size, mtime, now),
            )
            cur.executemany(
                "INSERT INTO doc_chunks"
                " (source_path, chunk_index, text, tokens, content_hash)"
                " VALUES (?,?,?,?,?)",
                [
                    (
                        path,
                        i,
                        piece,
                        _estimate_tokens(piece),
                        hashlib.sha1(piece.encode("utf-8")).hexdigest(),
                    )
                    for i, piece in enumerate(pieces)
                ],
            )
            self._conn.commit()
        return len(pieces)

    def remove(self, path: str) -> bool:
        """Remove one ingested source (file path) and its chunks.

        Returns True when a source row or chunks were actually deleted.
        """
        path = os.path.abspath(os.path.expanduser(path))
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("DELETE FROM doc_chunks WHERE source_path = ?", (path,))
            chunks_deleted = cur.rowcount
            cur.execute("DELETE FROM doc_sources WHERE path = ?", (path,))
            source_deleted = cur.rowcount
            self._conn.commit()
        self._invalidate_index()
        return chunks_deleted > 0 or source_deleted > 0

    def list_sources(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT s.path, s.kind, s.size, s.mtime, s.ingested_at,"
                " (SELECT COUNT(*) FROM doc_chunks c"
                "  WHERE c.source_path = s.path) AS chunks"
                " FROM doc_sources s ORDER BY s.path"
            ).fetchall()
        return [dict(r) for r in rows]

    # -- retrieval ------------------------------------------------------ #
    def _fingerprint(self) -> Tuple[int, int, int]:
        row = self._conn.execute(
            "SELECT COUNT(*), IFNULL(MAX(id),0), IFNULL(SUM(tokens),0)"
            " FROM doc_chunks"
        ).fetchone()
        return (row[0], row[1], row[2])

    def _index(self) -> SessionFactIndex:
        fp = self._fingerprint()
        if self._index_cache is not None and fp == self._index_fingerprint:
            return self._index_cache
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, source_path, text, tokens FROM doc_chunks"
                " ORDER BY id"
            ).fetchall()
        facts = [
            ("doc_%d" % r[0], r[2], r[3]) for r in rows
        ]
        index = SessionFactIndex(facts)
        self._index_cache = index
        self._index_fingerprint = fp
        return index

    def _invalidate_index(self) -> None:
        self._index_cache = None
        self._index_fingerprint = None

    def search(self, query: str, limit: Optional[int] = None) -> List[KnowledgeHit]:
        """Rank chunks against ``query``; returns [] on no corpus/match.

        Mirrors MemoryVault.retrieve's threshold+relative-floor policy:
        BM25 with score_threshold=0, then a floor of
        ``min_relative_score`` × top score.
        """
        if not (query or "").strip():
            return []
        index = self._index()
        if index.corpus_size == 0:
            return []
        ranked, _dropped = index.rank(
            query,
            limit=(limit or self.search_limit) * 4,
            score_threshold=0.0,
        )
        if not ranked:
            return []
        top = ranked[0][0]
        floor = top * self.min_relative_score if top > 0 else None
        # chunk row id -> (source_path, text, tokens) for citation building
        hits: List[KnowledgeHit] = []
        with self._lock:
            for score, kw, _val, tok in ranked:
                if floor is not None and score < floor:
                    break
                try:
                    chunk_id = int(kw.split("_", 1)[1])
                except (ValueError, IndexError):
                    continue
                row = self._conn.execute(
                    "SELECT source_path, chunk_index, text, tokens"
                    " FROM doc_chunks WHERE id = ?", (chunk_id,)
                ).fetchone()
                if row is None:
                    continue
                src = row[0]
                hits.append(KnowledgeHit(
                    slide_id="doc_%d" % chunk_id,
                    text=row[2],
                    source_path=src,
                    source_name=os.path.basename(src),
                    chunk_index=row[1],
                    score=score,
                    tokens=row[3],
                ))
                if len(hits) >= (limit or self.search_limit):
                    break
        return hits

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass
