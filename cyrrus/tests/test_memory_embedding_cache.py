"""M3.2: the semantic pass must not re-embed the corpus on every query, and
must not flood the context.

Both properties are measured in devtools/bench/embedding_probe.py against a
real model. These tests pin them with a fake embedder so they run in CI
without the optional extra.
"""
import math

import pytest

from cyrrus.memory import MemoryVault

pytest.importorskip("numpy", reason="numpy required for embedding tests")


def _unit_vector(cosine: float) -> list:
    return [cosine, math.sqrt(max(0.0, 1.0 - cosine ** 2))]


class CountingEmbedder:
    """Records exactly which texts each embed() call was asked to encode."""

    def __init__(self, vectors):
        self.vectors = vectors
        self.calls = []

    def embed(self, texts):
        batch = list(texts)
        self.calls.append(batch)
        return [self.vectors.get(t, [0.0, 0.0]) for t in batch]


@pytest.mark.asyncio
async def test_fact_vectors_are_not_recomputed_on_a_second_query(tmp_path):
    """The second query must embed only the query, not the stored facts."""
    embedder = CountingEmbedder({
        "xyz place: Lisbon": _unit_vector(0.75),
        "first query": [1.0, 0.0],
        "second query": [1.0, 0.0],
    })
    memory = MemoryVault(
        db_path=str(tmp_path / "cache.db"),
        embedder=embedder,
        embedding_min_score=0.68,
    )
    await memory.upsert("s1", "xyz_place", "Lisbon", 2)

    await memory.retrieve("s1", "first query", limit=3)
    assert embedder.calls == [["first query"], ["xyz place: Lisbon"]], (
        "first query should embed the query and the uncached fact, got %r"
        % (embedder.calls,)
    )

    await memory.retrieve("s1", "second query", limit=3)
    assert embedder.calls[2] == ["second query"], (
        "the cached fact must not be re-embedded, got %r" % (embedder.calls[2],)
    )
    assert len(embedder.calls) == 3


@pytest.mark.asyncio
async def test_rewritten_fact_is_reembedded_but_the_old_vector_stays_cached(tmp_path):
    """A changed value changes the fact text, so its vector must be rebuilt."""
    embedder = CountingEmbedder({
        "xyz place: Lisbon": _unit_vector(0.75),
        "xyz place: Porto": _unit_vector(0.9),
        "first query": [1.0, 0.0],
        "second query": [1.0, 0.0],
    })
    memory = MemoryVault(
        db_path=str(tmp_path / "rewrite.db"),
        embedder=embedder,
        embedding_min_score=0.68,
    )
    await memory.upsert("s1", "xyz_place", "Lisbon", 2)
    await memory.retrieve("s1", "first query", limit=3)

    await memory.upsert("s1", "xyz_place", "Porto", 2)
    slides = await memory.retrieve("s1", "second query", limit=3)

    assert "xyz place: Porto" in embedder.calls[-1], (
        "the rewritten fact must be embedded under its new text, got %r"
        % (embedder.calls[-1],)
    )
    assert "xyz place: Lisbon" not in embedder.calls[-1], (
        "the cached old vector must be reused, not recomputed"
    )
    assert [s.content for s in slides] == ["Fact: Porto"]


@pytest.mark.asyncio
async def test_embedding_pass_adds_at_most_one_fact(tmp_path):
    """Look-alike floods: only the strongest embedding-only fact may be added.

    Measured before this rule: 30 near-duplicate look-alikes pushed the
    distractor rate on bench near_dup_30 from 0.00 to 0.80.
    """
    embedder = CountingEmbedder({
        "alpha thing: one": _unit_vector(0.90),
        "beta thing: two": _unit_vector(0.80),
        "gamma thing: three": _unit_vector(0.75),
        "q": [1.0, 0.0],
    })
    memory = MemoryVault(
        db_path=str(tmp_path / "cap.db"),
        embedder=embedder,
        embedding_min_score=0.68,
    )
    for key, value in (
        ("alpha_thing", "one"),
        ("beta_thing", "two"),
        ("gamma_thing", "three"),
    ):
        await memory.upsert("s1", key, value, 2)

    slides = await memory.retrieve("s1", "q", limit=5)
    ids = [s.id for s in slides]
    assert ids == ["mem_alpha_thing"], (
        "only the highest-scoring embedding-only fact should be injected, got %r"
        % (ids,)
    )


@pytest.mark.asyncio
async def test_embedding_pass_is_a_fallback_when_keyword_already_matched(tmp_path):
    """A confirmed keyword hit must not attract a look-alike neighbour.

    Measured: with an additive pass, bench near_dup_30 still injected a
    distractor on more than half of its queries even when capped to one fact,
    because in a look-alike corpus the nearest neighbour is a look-alike.
    """
    embedder = CountingEmbedder({
        "alpha thing: one": _unit_vector(0.95),      # near-duplicate look-alike
        "user name: Alice": _unit_vector(0.60),
        "what is my name": [1.0, 0.0],
    })
    memory = MemoryVault(
        db_path=str(tmp_path / "fallback.db"),
        embedder=embedder,
        embedding_min_score=0.5,
    )
    await memory.upsert("s1", "user_name", "Alice", 2)
    await memory.upsert("s1", "alpha_thing", "one", 2)

    slides = await memory.retrieve("s1", "what is my name", limit=5)
    assert [s.id for s in slides] == ["mem_user_name"], (
        "a look-alike must not be added when keyword already answered, got %r"
        % ([s.id for s in slides],)
    )


@pytest.mark.asyncio
async def test_additive_mode_still_available(tmp_path):
    """Operators who want the old additive behaviour can ask for it."""
    embedder = CountingEmbedder({
        "alpha thing: one": _unit_vector(0.95),
        "user name: Alice": _unit_vector(0.60),
        "what is my name": [1.0, 0.0],
    })
    memory = MemoryVault(
        db_path=str(tmp_path / "additive.db"),
        embedder=embedder,
        embedding_min_score=0.5,
        embedding_fallback_only=False,
    )
    await memory.upsert("s1", "user_name", "Alice", 2)
    await memory.upsert("s1", "alpha_thing", "one", 2)

    slides = await memory.retrieve("s1", "what is my name", limit=5)
    assert [s.id for s in slides] == ["mem_user_name", "mem_alpha_thing"]


@pytest.mark.asyncio
async def test_semantic_mode_applies_the_keyword_relative_floor(tmp_path):
    """Semantic mode must prune weak lexical neighbours like keyword mode does.

    Before this, the semantic keyword pass ignored min_relative_score, so every
    fact sharing a common word came back no matter how weak its BM25 score.
    """
    embedder = CountingEmbedder({
        "alpha one: beta": _unit_vector(0.0),
        "alpha two: x": _unit_vector(0.0),
        "alpha beta": [1.0, 0.0],
    })
    memory = MemoryVault(
        db_path=str(tmp_path / "floor.db"),
        embedder=embedder,
        embedding_min_score=0.68,
        min_relative_score=0.99,
    )
    # The second fact matches only the query's weaker term, so its BM25 score
    # sits far below the top one and the floor must drop it.
    await memory.upsert("s1", "alpha_one", "beta", 3)
    await memory.upsert("s1", "alpha_two", "x", 3)

    slides = await memory.retrieve("s1", "alpha beta", limit=5)
    assert [s.id for s in slides] == ["mem_alpha_one"], (
        "the weaker lexical neighbour must be pruned by the relative floor, got %r"
        % ([s.id for s in slides],)
    )


@pytest.mark.asyncio
async def test_cap_is_configurable(tmp_path):
    """Operators can widen the cap; the default is the measured-safe one."""
    embedder = CountingEmbedder({
        "alpha thing: one": _unit_vector(0.90),
        "beta thing: two": _unit_vector(0.80),
        "q": [1.0, 0.0],
    })
    memory = MemoryVault(
        db_path=str(tmp_path / "cap2.db"),
        embedder=embedder,
        embedding_min_score=0.68,
        embedding_max_additions=2,
    )
    await memory.upsert("s1", "alpha_thing", "one", 2)
    await memory.upsert("s1", "beta_thing", "two", 2)

    slides = await memory.retrieve("s1", "q", limit=5)
    assert [s.id for s in slides] == ["mem_alpha_thing", "mem_beta_thing"]
