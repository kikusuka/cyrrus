"""Stable library API for harnesses (M4.2).

Embed Cyrrus memory in your own LLM harness without the gateway:

    from cyrrus import Cyrrus            # sync facade
    from cyrrus.library import AsyncCyrrus  # async facade

    mem = Cyrrus()                        # default store, session "default"
    mem.remember("user_name", "Ada Lovelace")
    ctx = mem.context_for(messages)       # what to inject this turn
    system_prompt += "\\n" + ctx["text"]

``context_for`` is the piece a harness actually calls per turn: it ranks
the session's facts against the latest user message, applies the same
profile/expiry/floor rules the gateway path uses, and returns ready-to-use
text plus the per-fact trace (why each fact was or was not sent).

Stability: ``LIBRARY_API_VERSION`` is "1". Methods listed in ``__all__``
are the contract; anything else is private and may change. Deprecations
follow the M5.6 policy once it lands.

Privacy: everything stays in the local SQLite store; no network calls are
made by this module (consolidation, if enabled on the vault, is the only
exception and is off by default).
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import threading
from typing import Any, Dict, List, Optional

from .memory import MemoryVault

log = logging.getLogger("cyrrus.library")


def _estimate_tokens(text: str) -> int:
    # Same heuristic as cyrrus.estimate_tokens; duplicated to avoid a
    # circular import through the package __init__.
    return max(1, len((text or "").split()))

LIBRARY_API_VERSION = "1"

_DEFAULT_SESSION = "default"
_CONTEXT_FACT_LIMIT = 5


def _last_user_text(messages) -> str:
    """Text of the most recent user message, for retrieval."""
    if not messages:
        return ""
    for msg in reversed(list(messages)):
        if isinstance(msg, dict) and msg.get("role") == "user":
            content = msg.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):  # OpenAI multipart content
                return " ".join(
                    part.get("text", "")
                    for part in content
                    if isinstance(part, dict)
                )
    return ""


def _render_facts(slides) -> str:
    """Deterministic context block from memory slides."""
    lines = []
    for slide in slides:
        content = getattr(slide, "content", "") or ""
        if content.startswith("Fact: "):
            content = content[len("Fact: "):]
        # Slide ids look like mem_user_name; strip the mem_ prefix for the
        # prompt, matching the gateway renderer's style.
        sid = getattr(slide, "id", "")
        key = sid[4:] if sid.startswith("mem_") else sid
        lines.append("- %s: %s" % (key, content))
    if not lines:
        return ""
    return "About the user:\n" + "\n".join(lines)


def compact_messages(
    messages: List[Dict[str, Any]],
    keep_recent: int = 4,
    max_tokens: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Deterministic history compaction for harnesses.

    Keeps the most recent ``keep_recent`` messages verbatim; everything
    older collapses to a single placeholder message so the model knows
    earlier turns existed. When ``max_tokens`` is set, oldest messages are
    dropped first (after compaction) until the word-count estimate fits.

    This is the no-LLM variant: pair it with your own summarizer if you
    want semantic compaction — the signature is intentionally the same
    shape as a drop-in replacement.
    """
    msgs = [m for m in (messages or []) if isinstance(m, dict)]
    if not msgs:
        return []

    if len(msgs) > keep_recent:
        older, recent = msgs[:-keep_recent], msgs[-keep_recent:]
        placeholder = {
            "role": "user",
            "content": "[%d earlier message(s) omitted]" % len(older),
        }
        msgs = [placeholder] + recent

    if max_tokens is not None:
        while len(msgs) > 1 and _messages_tokens(msgs) > max_tokens:
            msgs = msgs[1:]  # drop oldest first
    return msgs


def _messages_tokens(messages) -> int:
    total = 0
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            total += _estimate_tokens(content)
        elif isinstance(content, list):
            total += sum(
                _estimate_tokens(p.get("text", ""))
                for p in content
                if isinstance(p, dict)
            )
    return total


# --------------------------------------------------------------------------- #
# Async facade — the real implementation; safe on the caller's event loop.
# --------------------------------------------------------------------------- #
class AsyncCyrrus:
    """Async library facade over MemoryVault. See module docstring."""

    def __init__(self, db_path: Optional[str] = None, **vault_kwargs):
        self._vault = MemoryVault(db_path=db_path, **vault_kwargs)
        self._closed = False

    @property
    def api_version(self) -> str:
        return LIBRARY_API_VERSION

    # -- writes --------------------------------------------------------- #
    async def remember(
        self,
        key: str,
        value: str,
        session: Optional[str] = None,
    ) -> None:
        """Store or supersede a fact. ``key`` is a fact key like
        ``user_name``; ``value`` is the fact text."""
        await self._vault.upsert(
            session or _DEFAULT_SESSION,
            key,
            str(value),
            _estimate_tokens(str(value)),
        )

    async def forget(self, key: str, session: Optional[str] = None) -> bool:
        """Physically delete all versions of a fact. Returns True if any
        row was removed."""
        return await self._vault.forget_fact(session or _DEFAULT_SESSION, key)

    # -- reads ---------------------------------------------------------- #
    async def recall(
        self,
        query: str,
        session: Optional[str] = None,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        """Ranked active facts for ``query``: [{key, value, score}]."""
        slides = await self._vault.retrieve(
            session or _DEFAULT_SESSION, query, limit=limit
        )
        out = []
        for slide in slides:
            sid = getattr(slide, "id", "")
            key = sid[4:] if sid.startswith("mem_") else sid
            content = getattr(slide, "content", "") or ""
            if content.startswith("Fact: "):
                content = content[len("Fact: "):]
            out.append({"key": key, "value": content})
        return out

    async def context_for(
        self,
        messages,
        session: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Per-turn memory context for a chat message list.

        Returns {"text", "facts", "tokens", "trace"}: ``text`` is a ready
        block to append to the system prompt ("" when nothing matched),
        ``facts`` the injected {key, value} pairs, ``tokens`` their
        word-count estimate, and ``trace`` the vault's candidate decisions
        for explainability.
        """
        sid = session or _DEFAULT_SESSION
        query = _last_user_text(messages)
        slides = await self._vault.retrieve(
            sid, query, limit=_CONTEXT_FACT_LIMIT
        ) if query else []
        facts = []
        for slide in slides:
            s_id = getattr(slide, "id", "")
            key = s_id[4:] if s_id.startswith("mem_") else s_id
            content = getattr(slide, "content", "") or ""
            if content.startswith("Fact: "):
                content = content[len("Fact: "):]
            facts.append({"key": key, "value": content})
        text = _render_facts(slides)
        trace = getattr(self._vault, "last_retrieval_trace", None)
        return {
            "text": text,
            "facts": facts,
            "tokens": _estimate_tokens(text) if text else 0,
            "trace": trace.to_dict() if trace is not None else None,
        }

    async def facts(
        self,
        session: Optional[str] = None,
        include_superseded: bool = False,
    ) -> List[Dict[str, Any]]:
        """All stored facts for a session (browse/export)."""
        return await self._vault.export_facts(
            session or _DEFAULT_SESSION, include_superseded=include_superseded
        )

    async def history(
        self, key: str, session: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Full version timeline for one fact key."""
        return await self._vault.get_fact_history(
            session or _DEFAULT_SESSION, key
        )

    async def sessions(self) -> List[Dict[str, Any]]:
        """Sessions that have stored facts."""
        return await self._vault.list_sessions()

    async def aclose(self) -> None:
        self._closed = True


# --------------------------------------------------------------------------- #
# Sync facade — same API, runs everything on a private event loop so the
# vault's loop-bound state (init lock, thread pool) stays consistent no
# matter what loop the caller is on.
# --------------------------------------------------------------------------- #
class _PrivateLoop:
    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._loop.run_forever, name="cyrrus-library", daemon=True
        )
        self._thread.start()

    def run(self, coro, timeout: Optional[float] = None):
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout)

    def close(self):
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)
        self._loop.close()


class Cyrrus:
    """Sync facade with the same surface as AsyncCyrrus.

    All work runs on a private daemon event loop, so it is safe to call
    from sync code, from inside another event loop's thread, or from
    multiple threads.
    """

    def __init__(self, db_path: Optional[str] = None, **vault_kwargs):
        self._impl = AsyncCyrrus(db_path=db_path, **vault_kwargs)
        self._loop = _PrivateLoop()

    @property
    def api_version(self) -> str:
        return LIBRARY_API_VERSION

    def remember(self, key, value, session=None):
        return self._loop.run(
            self._impl.remember(key, value, session=session)
        )

    def forget(self, key, session=None):
        return self._loop.run(self._impl.forget(key, session=session))

    def recall(self, query, session=None, limit=5):
        return self._loop.run(
            self._impl.recall(query, session=session, limit=limit)
        )

    def context_for(self, messages, session=None):
        return self._loop.run(
            self._impl.context_for(messages, session=session)
        )

    def facts(self, session=None, include_superseded=False):
        return self._loop.run(
            self._impl.facts(
                session=session, include_superseded=include_superseded
            )
        )

    def history(self, key, session=None):
        return self._loop.run(self._impl.history(key, session=session))

    def sessions(self):
        return self._loop.run(self._impl.sessions())

    def close(self):
        try:
            self._loop.run(self._impl.aclose(), timeout=5)
        except Exception:
            pass
        self._loop.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False
