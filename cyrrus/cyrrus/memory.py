from __future__ import annotations
import asyncio
import hashlib
import logging
import os
import re
import time
from typing import Optional, List, Dict, Any, Iterable
from .data import Slide
from .backend import MemoryBackend, validate_session_id, validate_keyword
from .sqlite_backend import SQLiteBackend, default_db_path
from .bm25 import bm25_rank_facts
from .trace import Trace

log = logging.getLogger("cyrrus.memory")

# Stable identity facts that are injected every turn, within a small budget,
# regardless of query overlap (M3.3). Generic questions like "tell me about
# myself" share no tokens with fact keys, so BM25 alone finds nothing. The
# set is deliberately small — one active fact per key — and configurable via
# ``profile_keys``; an empty list disables the channel entirely.
DEFAULT_PROFILE_KEYS = frozenset({
    "user_name",
    "user_location",
    "user_job",
    "user_workplace",
    "user_preference",
})


def _text_hash(text: str) -> str:
    """Cache key for a fact's vector: the text itself, not the fact row."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class MemoryVault:
    """
    Stores facts per session and retrieves the ones most relevant to
    whatever the user just said.

    Retrieval has two modes:
    - Keyword (default): BM25 word overlap scoring.
    - Semantic (opt-in): pass embedder= or embedding_model= to use fastembed.
      When an embedder is active, keyword/alias matches (BM25) are returned
      first in ranking order, under the same relative-score floor the keyword
      path uses. The embedding pass is a FALLBACK: only when keyword found
      nothing does it add up to embedding_max_additions (default 1) facts with
      cosine score >= embedding_min_score. Additive behaviour is available via
      embedding_fallback_only=False, but measured worse on look-alike corpora.

    Pass an embedder to use semantic retrieval without loading a second model:

        bot = Projector(config, llm_call=my_llm,
                        memory=MemoryVault(embedder=my_router.model))

    embedding_min_score defaults to 0.60, measured with BAAI/bge-small-en-v1.5
    in devtools/bench/embedding_probe.py: 1.000 paraphrase recall with no
    distractor or stale-fact cost on six precision scenarios. Fact vectors are
    cached in SQLite, so a query encodes only itself. Lower the score to admit
    more facts; raise it to be stricter.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        max_facts_per_session: Optional[int] = None,
        max_fact_value_length: int = 2000,
        embedder: object = None,
        embedding_model: Optional[str] = None,
        embedding_min_score: float = 0.60,
        embedding_max_additions: int = 1,
        embedding_fallback_only: bool = True,
        backend: Optional[MemoryBackend] = None,
        trace_values: bool = False,
        min_relative_score: float = 0.5,
        pinned_keys: Optional[Iterable[str]] = None,
        max_df_fraction: float = 0.5,
        retriever: object = None,
        retriever_config: Optional[dict] = None,
        profile_keys: Optional[Iterable[str]] = None,
        profile_max_facts: int = 10,
        profile_max_tokens: int = 100,
        fact_ttl_days: Optional[float] = 30.0,
    ):
        self.max_facts_per_session = max_facts_per_session
        self.max_fact_value_length = max_fact_value_length
        self._embedder = embedder
        self._np = None
        # 0.60, not 0.68: measured in devtools/bench/embedding_probe.py. With
        # the relative floor and fallback rules in place, 0.60 reaches
        # paraphrase recall 1.000 across six precision scenarios with distractor
        # rate and stale leaks still 0.00; 0.68 found only 3 of 10 paraphrases.
        self._embedding_min_score = embedding_min_score
        # Cap on embedding-only facts per retrieval. Measured in
        # devtools/bench/embedding_probe.py: without a cap, 30 near-duplicate
        # look-alikes pushed the distractor rate on bench near_dup_30 from
        # 0.00 (keyword) to 0.80, i.e. the semantic pass undid the precision
        # the temporal layer exists to provide. One fact per query is what
        # the paraphrase scenario needs, so that is the default.
        if int(embedding_max_additions) < 1:
            raise ValueError("embedding_max_additions must be >= 1")
        self._embedding_max_additions = int(embedding_max_additions)
        # Cache namespace for stored fact vectors; must change if the model
        # changes, since vectors from different models are not comparable.
        self._embedding_model_name = type(embedder).__name__ if embedder is not None else None
        # Semantics of the second pass. Measured on bench near_dup_30: an
        # additive pass (embedding facts added ALWAYS) kept injecting
        # look-alikes on more than half of its queries even when capped to one
        # fact -- in a look-alike corpus the nearest neighbour is a look-alike.
        # As a fallback (only when keyword found nothing) the same model
        # recovers zero-overlap paraphrases without touching precision.
        self._embedding_fallback_only = bool(embedding_fallback_only)
        self.trace_values = trace_values
        self.min_relative_score = float(min_relative_score)
        self.pinned_keys = set(pinned_keys or ())
        self.max_df_fraction = float(max_df_fraction)
        self.last_retrieval_trace: Optional[Trace] = None

        # Profile channel (M3.3): stable facts injected every turn. ``None``
        # selects DEFAULT_PROFILE_KEYS; an empty iterable disables it.
        self.profile_keys = profile_keys
        self.profile_max_facts = int(profile_max_facts)
        self.profile_max_tokens = int(profile_max_tokens)
        if self.profile_max_facts < 0 or self.profile_max_tokens < 0:
            raise ValueError("profile_max_facts and profile_max_tokens must be >= 0")

        # Topic expiry (M3.5): facts whose last_accessed is older than this
        # many days stop being injected. last_accessed is refreshed by touch()
        # on every injection, so stable facts that are actually used never
        # expire; idle facts do. Facts are never deleted — they remain in the
        # store and stay visible in History/export. None selects the default
        # (30 days); 0 disables expiry. Applies to the default indexed keyword
        # retriever; custom retriever plugins and the opt-in semantic path
        # do not enforce it.
        self.fact_ttl_days = (
            30.0 if fact_ttl_days is None else float(fact_ttl_days)
        )
        if self.fact_ttl_days < 0:
            raise ValueError("fact_ttl_days must be >= 0")

        # Optional Retriever plugin. None keeps the backend's indexed BM25
        # path (the zero-config default). A string is resolved through the
        # "cyrrus.plugins" group; an object is used as-is.
        if isinstance(retriever, str):
            from .plugins import resolve_plugin

            plugin_config = dict(retriever_config or {})
            plugin_config.setdefault("max_df_fraction", self.max_df_fraction)
            if db_path:
                plugin_config.setdefault("db_path", db_path)
            self._retriever = resolve_plugin(
                "retriever",
                retriever,
                plugin_config,
            )
        else:
            self._retriever = retriever
        if self._retriever is not None and not callable(
            getattr(self._retriever, "rank", None)
        ):
            raise TypeError(
                "retriever must define rank(facts, query, limit=..., "
                "score_threshold=...)"
            )

        # Embeddings are opt-in only.  Default retrieval is keyword (BM25).
        # Only load an embedding model if the caller explicitly passes
        # embedder= or embedding_model=.
        if embedder is not None:
            self._try_load_numpy()
        elif embedding_model is not None:
            self._try_load_embedder(embedding_model)

        # Use provided backend or default to SQLite (singleton per DB path)
        if db_path is None:
            db_path = default_db_path()
        if backend is not None:
            self._backend = backend
        else:
            from .sqlite_backend import get_backend
            self._backend = get_backend(db_path)
        
        # Initialize the backend (synchronous for SQLite, wrapped in backend if needed)
        # We'll lazy-initialize on first operation to avoid async issues in __init__
        self._initialized = False

    @property
    def profile_keys(self):
        """Fact keys always considered for injection (empty set = disabled)."""
        return self._profile_keys

    @profile_keys.setter
    def profile_keys(self, value):
        if value is None:
            self._profile_keys = set(DEFAULT_PROFILE_KEYS)
        else:
            self._profile_keys = {
                key for key in value
                if isinstance(key, str) and key.strip()
            }

    def _try_load_numpy(self):
        try:
            import numpy as np
            self._np = np
        except ImportError:
            log.warning("numpy not available — falling back to keyword retrieval.")
            self._embedder = None

    def _try_load_embedder(self, model_name: str):
        try:
            from fastembed import TextEmbedding
            import numpy as np
            self._embedder = TextEmbedding(model_name=model_name)
            self._np = np
            self._embedding_model_name = model_name
            log.info("MemoryVault: semantic retrieval enabled (%s).", model_name)
        except ImportError:
            log.info("fastembed not installed — using keyword retrieval. "
                     "Install with: pip install cyrrus[embeddings]")
        except Exception as e:
            log.warning("Embedding model failed to load (%s) — using keyword retrieval.", e)

    async def _ensure_initialized(self):
        """Ensure the backend is initialized before operations."""
        if not self._initialized:
            try:
                await self._backend.init_db()
                self._initialized = True
            except Exception as e:
                log.warning("Backend initialization failed: %s", e)
                raise

    async def upsert(self, session_id: str, keyword: str, value: str, tokens: int):
        validate_session_id(session_id)
        validate_keyword(keyword)
        await self._ensure_initialized()
        await self._backend.upsert(
            session_id, keyword, value, tokens,
            self.max_facts_per_session,
            self.max_fact_value_length
        )

    async def retire_by_text(self, session_id: str, text: str) -> int:
        """Retire active facts that a raw user statement corrects.

        Returns the number of facts retired.  Backends without supersession
        support simply retire nothing.
        """
        validate_session_id(session_id)
        await self._ensure_initialized()
        try:
            return await self._backend.retire_by_text(session_id, text)
        except NotImplementedError:
            return 0

    async def retrieve(
        self,
        session_id: str,
        user_input: str,
        limit: int = 3,
        trace: Optional[Trace] = None,
        pinned_keys: Optional[Iterable[str]] = None,
        max_df_fraction: Optional[float] = None,
    ) -> list:
        # Legacy contract (tests/test_failsafe.py::test_isolation): reading with a
        # falsy session id returns no facts instead of raising. Writes stay strict.
        if session_id is None or (isinstance(session_id, str) and not session_id.strip()):
            return []
        validate_session_id(session_id)
        trace_obj = trace if trace is not None else Trace(
            session_id=session_id, include_values=self.trace_values
        )
        trace_obj.session_id = session_id
        await self._ensure_initialized()

        if self._embedder is not None and self._np is not None:
            # Semantic path needs every active fact for the embedding pass.
            rows = await self._backend.retrieve_current(session_id, limit=None)
            if not rows:
                self.last_retrieval_trace = trace_obj
                return []
            slides = await self._semantic_retrieve(
                rows, user_input, limit, trace=trace_obj
            )
        else:
            # Keyword path: rank via the backend (per-session inverted index
            # in SQLiteBackend). Rankings are identical to bm25_rank_facts
            # over ALL active facts (limit=None), but without re-scanning
            # and re-ranking the whole corpus on every call.
            pins = set(self.pinned_keys)
            if pinned_keys:
                pins.update(pinned_keys)
            df_limit = (
                self.max_df_fraction
                if max_df_fraction is None
                else float(max_df_fraction)
            )
            fetch_limit = limit + len(pins)
            if self._retriever is not None:
                # Explicit Retriever plugin: fetch active facts and let the
                # plugin rank them. The default backend path stays indexed.
                rows = await self._backend.retrieve_current(
                    session_id, limit=None
                )
                try:
                    ranked = self._retriever.rank(
                        rows,
                        user_input,
                        limit=fetch_limit,
                        score_threshold=0.0,
                        max_df_fraction=df_limit,
                        remove_stopwords=True,
                    )
                except TypeError:
                    # Older/simpler plugins may not accept tuning kwargs.
                    ranked = self._retriever.rank(
                        rows,
                        user_input,
                        limit=fetch_limit,
                        score_threshold=0.0,
                    )
                ranked = [tuple(row) for row in ranked]
                dropped = []
                explained = []
                for pos, (score, kw, val, tok) in enumerate(ranked):
                    explained.append(
                        (score, kw, val, tok, True, None)
                        if pos < limit
                        else (score, kw, val, tok, False, "below_limit")
                    )
                term_meta = {}
            else:
                min_accessed = (
                    time.time() - self.fact_ttl_days * 86400.0
                    if self.fact_ttl_days > 0
                    else None
                )
                try:
                    ranked, dropped, explained, term_meta = (
                        await self._backend.retrieve_ranked(
                            session_id,
                            user_input,
                            limit=fetch_limit,
                            score_threshold=0.0,
                            explain=True,
                            max_df_fraction=df_limit,
                            remove_stopwords=True,
                            with_terms=True,
                            min_last_accessed=min_accessed,
                        )
                    )
                except TypeError:
                    # Backend predates the explain/term-weighting kwargs.  Rank
                    # normally and synthesize the bounded candidate list.
                    try:
                        ranked, dropped = await self._backend.retrieve_ranked(
                            session_id,
                            user_input,
                            limit=fetch_limit,
                            score_threshold=0.0,
                            max_df_fraction=df_limit,
                            remove_stopwords=True,
                        )
                    except TypeError:
                        ranked, dropped = await self._backend.retrieve_ranked(
                            session_id,
                            user_input,
                            limit=fetch_limit,
                            score_threshold=0.0,
                        )
                    explained = []
                    for pos, (score, kw, val, tok) in enumerate(ranked):
                        explained.append(
                            (score, kw, val, tok, True, None)
                            if pos < limit
                            else (score, kw, val, tok, False, "below_limit")
                        )
                    term_meta = {}
            if term_meta:
                trace_obj.terms.update(term_meta)
            self._last_retrieve_dropped_below_threshold = list(dropped)
            top_score = ranked[0][0] if ranked else 0.0
            floor = (
                top_score * self.min_relative_score if top_score > 0 else None
            )
            kept = []
            floor_dropped = []
            for pos, row in enumerate(ranked):
                score, kw, _val, _tok = row
                if pos == 0 or (floor is not None and score >= floor) or kw in pins:
                    kept.append(row)
                else:
                    floor_dropped.append(
                        {"key": kw, "reason": "below_relative_floor"}
                    )
            self._last_retrieve_dropped_below_threshold.extend(floor_dropped)
            kept_keys = {row[1] for row in kept}
            for score, kw, val, tok, included, drop_reason in explained:
                if included and kw not in kept_keys:
                    included = False
                    drop_reason = "below_relative_floor"
                elif (
                    not included
                    and drop_reason != "expired"
                    and floor is not None
                    and score < floor
                ):
                    drop_reason = "below_relative_floor"
                elif included and kw in pins and score < (floor or 0):
                    drop_reason = None
                trace_obj.add_fact(
                    kw,
                    score,
                    val,
                    included,
                    reason=(
                        "pinned"
                        if included and kw in pins and score < (floor or 0)
                        else ("included" if included else None)
                    ),
                    dropped_reason=drop_reason,
                )
            slides = [
                Slide(
                    id=f"mem_{kw}",
                    type="memory",
                    content=f"Fact: {val}",
                    tokens=tok,
                    priority=800,
                )
                for _, kw, val, tok in kept
            ]

        slides = await self._merge_profile_slides(session_id, slides, trace_obj)

        self.last_retrieval_trace = trace_obj
        if slides:
            touched = [s.id.replace("mem_", "") for s in slides]
            await self._backend.touch(session_id, touched)

        return slides

    async def _profile_rows(self, session_id: str) -> list:
        """Active (keyword, value, tokens) rows whose key is a profile key.

        Uses the backend's targeted query when it has one; custom backends
        fall back to filtering ``retrieve_current``.
        """
        method = getattr(self._backend, "active_facts_for_keys", None)
        if method is not None:
            return await method(session_id, sorted(self._profile_keys))
        rows = await self._backend.retrieve_current(session_id, limit=None)
        return [row for row in rows if row[0] in self._profile_keys]

    async def _merge_profile_slides(
        self, session_id: str, slides: list, trace: Optional[Trace]
    ) -> list:
        """Add profile facts retrieval would otherwise miss (M3.3).

        Profile facts are injected every turn, bounded by ``profile_max_facts``
        and ``profile_max_tokens``, so generic questions ("tell me about
        myself") are not answered blind. A profile fact that already ranked is
        not duplicated; it is only flagged ``is_profile``. New injections are
        traced with reason ``"profile"`` and prepended so identity facts lead
        the context. Ranked slides keep their own reasons — a fact sent
        because it matched the query is not relabelled.
        """
        if (
            not self._profile_keys
            or self.profile_max_facts < 1
            or self.profile_max_tokens < 1
        ):
            return slides

        present = set()
        for slide in slides:
            if slide.id.startswith("mem_"):
                key = slide.id[len("mem_"):]
                present.add(key)
                if key in self._profile_keys:
                    slide.is_profile = True

        rows = await self._profile_rows(session_id)
        added = []
        used_tokens = 0
        for kw, val, tok in rows:
            if kw in present:
                continue
            if len(added) >= self.profile_max_facts:
                break
            if used_tokens + tok > self.profile_max_tokens:
                continue
            added.append(Slide(
                id=f"mem_{kw}",
                type="memory",
                content=f"Fact: {val}",
                tokens=tok,
                # Above the 800 episodic-fact priority: identity outranks
                # topical recall when the token budget gets tight.
                priority=900,
                is_profile=True,
            ))
            present.add(kw)
            used_tokens += tok
            if trace is not None:
                trace.add_fact(kw, 0.0, val, True, reason="profile")

        return added + slides

    async def _embed_fact_texts(self, fact_texts: list, dim: int) -> list:
        """Vectors for fact texts, encoding only the ones not already cached.

        A fact's vector depends only on its text, so it is cached by
        (sha256(text), model) in the backend. Before this cache existed, every
        query re-encoded the whole active set -- measured at 6.8 s per query
        for 200 facts (devtools/bench/embedding_probe.py). Backends without
        the cache API (custom backends) fall back to encoding everything,
        which is the previous behavior.
        """
        model = self._embedding_model_name or "unknown"
        hashes = [_text_hash(text) for text in fact_texts]
        backend = self._backend
        can_cache = hasattr(backend, "get_cached_vectors") and hasattr(
            backend, "put_cached_vectors"
        )

        cached: Dict[str, list] = {}
        if can_cache:
            cached = await backend.get_cached_vectors(model, hashes, dim=dim)

        missing = [
            (index, hashes[index], text)
            for index, text in enumerate(fact_texts)
            if hashes[index] not in cached
        ]
        if missing:
            vectors = list(self._embedder.embed([text for _, _, text in missing]))
            fresh = []
            for (index, text_hash, _text), vector in zip(missing, vectors):
                values = [float(x) for x in vector]
                cached[text_hash] = values
                fresh.append((text_hash, values))
            if can_cache and fresh:
                await backend.put_cached_vectors(model, fresh)

        # Restore the caller's row order; the cache dict does not preserve it.
        return [cached[text_hash] for text_hash in hashes]

    async def _semantic_retrieve(
        self, rows: list, user_input: str, limit: int, trace: Optional[Trace] = None
    ) -> list:
        try:
            # --- Pass 1: keyword/alias (BM25) matches first ---
            keyword_ranked = bm25_rank_facts(rows, user_input, limit=limit, score_threshold=0.0)
            # The keyword path applies a relative floor (min_relative_score);
            # this pass must apply the SAME rule, or semantic mode admits weak
            # lexical neighbours the keyword path drops. Measured: bench
            # near_dup_30 injected look-alike facts on every probe, at every
            # embedding threshold, purely from this pass.
            top_score = keyword_ranked[0][0] if keyword_ranked else 0.0
            floor = (
                top_score * self.min_relative_score if top_score > 0 else None
            )
            pins = set(self.pinned_keys)
            dropped = []
            kept_keyword = []
            for pos, row in enumerate(keyword_ranked):
                score, kw, val, tok = row
                if pos == 0 or floor is None or score >= floor or kw in pins:
                    kept_keyword.append(row)
                else:
                    dropped.append({"key": kw, "reason": "below_relative_floor"})
                    if trace is not None:
                        trace.add_fact(
                            kw,
                            score,
                            val,
                            False,
                            dropped_reason="below_relative_floor",
                        )

            keyword_kws = {kw for _, kw, _, _ in kept_keyword}
            keyword_slides = []
            for score, kw, val, tok in kept_keyword:
                if trace is not None:
                    trace.add_fact(
                        kw, score, val, True, reason="included"
                    )
                keyword_slides.append(Slide(
                    id=f"mem_{kw}",
                    type="memory",
                    content=f"Fact: {val}",
                    tokens=tok,
                    priority=800,
                ))

            # --- Pass 2: embedding-only matches for non-keyword facts ---
            remaining_rows = [r for r in rows if r[0] not in keyword_kws]
            embedding_slides = []

            if remaining_rows and (
                not self._embedding_fallback_only or not keyword_slides
            ):
                fact_texts = [
                    f"{kw.replace('_', ' ')}: {val}" if val else kw.replace("_", " ")
                    for kw, val, _ in remaining_rows
                ]

                query_emb = self._np.array(
                    list(self._embedder.embed([user_input]))[0]
                )
                fact_embs = self._np.array(
                    await self._embed_fact_texts(fact_texts, len(query_emb))
                )

                norms = (
                    self._np.linalg.norm(fact_embs, axis=1)
                    * self._np.linalg.norm(query_emb)
                )
                norms[norms == 0] = 1e-9
                scores = fact_embs.dot(query_emb) / norms

                admitted = []
                for idx, score in enumerate(scores):
                    kw, val, tok = remaining_rows[idx]
                    if score >= self._embedding_min_score:
                        admitted.append((float(score), kw, val, tok))
                    else:
                        if trace is not None:
                            trace.add_fact(
                                kw,
                                float(score),
                                val,
                                False,
                                dropped_reason="below_threshold",
                            )
                        dropped.append({"key": kw, "reason": "below threshold"})

                # Strongest first, then cap. Ordering matters for the cap: it
                # decides which single fact survives a look-alike flood.
                admitted.sort(key=lambda item: -item[0])
                for score, kw, val, tok in admitted[: self._embedding_max_additions]:
                    if trace is not None:
                        trace.add_fact(kw, score, val, True, reason="included")
                    embedding_slides.append(Slide(
                        id=f"mem_{kw}",
                        type="memory",
                        content=f"Fact: {val}",
                        tokens=tok,
                        priority=800,
                    ))
                for score, kw, val, _tok in admitted[self._embedding_max_additions:]:
                    if trace is not None:
                        trace.add_fact(
                            kw,
                            score,
                            val,
                            False,
                            dropped_reason="beyond embedding cap",
                        )
                    dropped.append({"key": kw, "reason": "beyond embedding cap"})

            # Combine: keyword matches first, then embedding matches.
            # De-duplicate by fact id and cap at the limit.
            all_slides = keyword_slides + embedding_slides
            seen_ids = set()
            final_slides = []
            for s in all_slides:
                if s.id not in seen_ids:
                    seen_ids.add(s.id)
                    final_slides.append(s)
                if len(final_slides) >= limit:
                    break

            self._last_retrieve_dropped_below_threshold = dropped
            return final_slides

        except Exception as e:
            log.warning("Semantic retrieval failed (%s) — falling back to keywords.", e)
            return self._keyword_retrieve(rows, user_input, limit)

    def _keyword_retrieve(self, rows: list, user_input: str, limit: int) -> list:
        ranked = bm25_rank_facts(rows, user_input, limit=limit, score_threshold=0.0)
        included_kws = {kw for _, kw, _, _ in ranked}
        
        # Track dropped facts (below threshold - score <= 0)
        self._last_retrieve_dropped_below_threshold = []
        for kw, val, tok in rows:
            if kw not in included_kws:
                self._last_retrieve_dropped_below_threshold.append({"key": kw, "reason": "below threshold"})
        
        return [
            Slide(
                id=f"mem_{kw}",
                type="memory",
                content=f"Fact: {val}",
                tokens=tok,
                priority=800,
            )
            for _, kw, val, tok in ranked
        ]


    async def related_facts(
        self, session_id: str, text: str, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Top BM25 facts for ``text`` — consolidation candidates (M3.4).

        Returns dicts {key, value, tokens, score} for active facts only.
        Expiry is NOT applied here: consolidation should see facts the user
        may still want to correct, including idle ones.
        """
        validate_session_id(session_id)
        await self._ensure_initialized()
        try:
            ranked, _dropped = await self._backend.retrieve_ranked(
                session_id,
                text,
                limit=limit,
                score_threshold=0.0,
                max_df_fraction=self.max_df_fraction,
                remove_stopwords=True,
            )
        except TypeError:
            ranked, _dropped = await self._backend.retrieve_ranked(
                session_id, text, limit=limit, score_threshold=0.0
            )
        return [
            {"key": kw, "value": val, "tokens": tok, "score": float(score)}
            for score, kw, val, tok in ranked
        ]

    async def retire_fact(self, session_id: str, keyword: str) -> bool:
        """Soft-retire one fact by key (invalid_at set, history kept).

        Used by consolidation DELETE decisions — supersession semantics,
        never a silent delete. Returns True if a row was retired.
        """
        validate_session_id(session_id)
        validate_keyword(keyword)
        await self._ensure_initialized()
        try:
            return await self._backend.retire_fact(session_id, keyword)
        except NotImplementedError:
            return False

    async def delete_session(self, session_id: str) -> int:
        """
        Delete all facts for a given session. Useful for GDPR compliance
        (right to be forgotten) and session cleanup.

        Returns the number of facts deleted.
        """
        validate_session_id(session_id)
        await self._ensure_initialized()
        return await self._backend.delete_session(session_id)

    async def get_fact_history(self, session_id: str, keyword: str) -> list:
        """
        Retrieve the full timeline of a fact for a given (session_id, keyword) pair.
        Returns all versions ordered by valid_at, including both current and superseded facts.
        
        Returns a list of dicts with keys: value, tokens, valid_at, invalid_at
        """
        validate_session_id(session_id)
        validate_keyword(keyword)
        await self._ensure_initialized()
        return await self._backend.get_fact_history(session_id, keyword)

    async def forget_fact(self, session_id: str, key: str) -> bool:
        """
        Physically delete ALL rows for (session_id, key), including
        superseded versions.

        Returns True if at least one row was deleted.
        """
        validate_session_id(session_id)
        validate_keyword(key)
        await self._ensure_initialized()
        return await self._backend.forget_fact(session_id, key)

    async def forget_session(self, session_id: str) -> int:
        """
        Delete all facts for a session.

        Returns the number of facts deleted.
        """
        validate_session_id(session_id)
        await self._ensure_initialized()
        return await self._backend.forget_session(session_id)

    async def export_facts(
        self, session_id: str, include_superseded: bool = False
    ) -> list[dict]:
        """
        Export facts for a session as JSON-serializable dicts.

        Args:
            session_id: The session identifier
            include_superseded: If True, include superseded versions.

        Returns:
            List of dicts with keys: key, value, created, invalid_at.
            Ordered by creation.
        """
        validate_session_id(session_id)
        await self._ensure_initialized()
        return await self._backend.export_facts(session_id, include_superseded)

    async def list_sessions(self) -> List[Dict[str, Any]]:
        """
        List all sessions with their active fact counts.

        Returns:
            List of dicts with session information.
        """
        await self._ensure_initialized()
        return await self._backend.list_sessions()
