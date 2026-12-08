"""
Tests for topic expiry (M3.5): facts whose last_accessed is older than
memory.fact_ttl_days stop being injected, while fresh facts are unaffected.

Expiry is idle-based: last_accessed is refreshed by touch() every time a
fact is actually injected, so stable/profile facts that are sent every turn
never grow idle. Facts are never deleted — they stay in the store, visible
in History/export, they just stop competing for the context budget.
"""
import sqlite3
import time

import pytest

from cyrrus.config import DEFAULTS, validate_config
from cyrrus.memory import MemoryVault


def _backdate(db_path, session_id, days):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "UPDATE facts SET last_accessed=? WHERE session_id=?",
            (time.time() - days * 86400.0, session_id),
        )
        conn.commit()
    finally:
        conn.close()


def _last_accessed(db_path, session_id, keyword):
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT last_accessed FROM facts "
            "WHERE session_id=? AND keyword=? AND invalid_at IS NULL",
            (session_id, keyword),
        ).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def _slide_keys(slides):
    return {s.id[len("mem_"):] if s.id.startswith("mem_") else s.id
            for s in slides}


async def test_idle_fact_is_not_injected(tmp_path):
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db)  # default fact_ttl_days=30
    await vault.upsert("s", "user_trip", "plan a trip to Rome in May", 8)
    await vault.upsert("s", "user_dinner", "plan a dinner party", 6)
    _backdate(db, "s", 40)  # both facts idle for 40 days -> both expire

    slides = await vault.retrieve("s", "plan the Rome trip", limit=5)
    assert "user_trip" not in _slide_keys(slides)


async def test_fresh_fact_is_injected(tmp_path):
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db)
    await vault.upsert("s", "user_trip", "plan a trip to Rome in May", 8)
    # last_accessed is ~now: well inside the 30-day TTL.

    slides = await vault.retrieve("s", "plan the Rome trip", limit=5)
    assert "user_trip" in _slide_keys(slides)


async def test_mixed_fresh_and_idle_facts(tmp_path):
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db)
    await vault.upsert("s", "user_trip", "plan a trip to Rome in May", 8)
    await vault.upsert("s", "user_dinner", "plan a dinner party", 6)
    # Age only the travel fact; the dinner fact stays fresh.
    conn = sqlite3.connect(db)
    try:
        conn.execute(
            "UPDATE facts SET last_accessed=? WHERE session_id=? AND keyword=?",
            (time.time() - 40 * 86400.0, "s", "user_trip"),
        )
        conn.commit()
    finally:
        conn.close()

    slides = await vault.retrieve("s", "plan the Rome trip dinner", limit=5)
    keys = _slide_keys(slides)
    assert "user_trip" not in keys
    assert "user_dinner" in keys


async def test_ttl_zero_disables_expiry(tmp_path):
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db, fact_ttl_days=0)
    await vault.upsert("s", "user_trip", "plan a trip to Rome in May", 8)
    _backdate(db, "s", 400)

    slides = await vault.retrieve("s", "plan the Rome trip", limit=5)
    assert "user_trip" in _slide_keys(slides)


async def test_expired_candidate_is_traced(tmp_path):
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db)
    await vault.upsert("s", "user_trip", "plan a trip to Rome in May", 8)
    _backdate(db, "s", 40)

    await vault.retrieve("s", "plan the Rome trip", limit=5)
    candidates = vault.last_retrieval_trace.to_dict()["candidates"]
    expired = [c for c in candidates
               if c.get("id") == "user_trip" or c.get("key") == "user_trip"]
    assert expired, "expired fact should still appear in the candidate trace"
    assert expired[0].get("dropped_reason") == "expired"
    assert expired[0].get("included") is False


async def test_successful_retrieval_refreshes_idle_clock(tmp_path):
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db)
    await vault.upsert("s", "user_trip", "plan a trip to Rome in May", 8)
    # 20 days idle: still inside the 30-day TTL, so it is retrieved and the
    # touch() refreshes last_accessed back to ~now.
    _backdate(db, "s", 20)

    slides = await vault.retrieve("s", "plan the Rome trip", limit=5)
    assert "user_trip" in _slide_keys(slides)
    assert _last_accessed(db, "s", "user_trip") > time.time() - 3600


async def test_profile_facts_are_exempt(tmp_path):
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db)
    await vault.upsert("s", "user_name", "Ada Lovelace", 4)
    _backdate(db, "s", 400)  # profile facts are sent every turn -> always fresh

    slides = await vault.retrieve("s", "tell me about myself", limit=5)
    keys = _slide_keys(slides)
    # The profile channel does not go through the ranked path, so expiry
    # must not silently drop stable identity facts.
    assert "user_name" in keys


async def test_touch_refreshes_cached_index_access(tmp_path):
    """touch() must update the cached index's access times, not just the DB.

    The index is deliberately not rebuilt on touch (own commits do not bump
    data_version), so without this a frequently-used fact would look idle
    to expiry and could be dropped despite being injected every turn.
    """
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db)
    await vault.upsert("s", "user_trip", "plan a trip to Rome in May", 8)
    _backdate(db, "s", 20)  # idle but inside the 30-day TTL

    slides = await vault.retrieve("s", "plan the Rome trip", limit=5)
    assert "user_trip" in _slide_keys(slides)

    backend = vault._backend
    entry = backend._indexes.get("s")
    assert entry is not None, "expected a cached per-session index"
    idx = entry["index"]
    pos = idx.kw_index["user_trip"]
    assert idx.accessed[pos] > time.time() - 3600, (
        "cached index access time was not refreshed by touch()"
    )


async def test_expired_facts_stay_in_store(tmp_path):
    """Expiry hides facts from injection; it never deletes them."""
    db = str(tmp_path / "expiry.db")
    vault = MemoryVault(db_path=db)
    await vault.upsert("s", "user_trip", "plan a trip to Rome in May", 8)
    _backdate(db, "s", 40)
    await vault.retrieve("s", "plan the Rome trip", limit=5)

    exported = await vault.export_facts("s")
    assert any(f.get("key") == "user_trip" or f.get("keyword") == "user_trip"
               for f in exported)


def test_config_defaults():
    memory = DEFAULTS["memory"]
    assert memory["fact_ttl_days"] == 30
    # Warm-up is on by default (M3.5): indexes for the most-recently-used
    # sessions are pre-built on a background thread at gateway startup.
    assert memory["warmup_sessions"] == 8


def test_config_rejects_negative_ttl(tmp_path):
    cfg = {
        "gateway": {"host": "127.0.0.1", "port": 0},
        "memory": {"db_path": str(tmp_path / "x.db"), "fact_ttl_days": -1},
    }
    with pytest.raises(ValueError):
        validate_config(cfg)


def test_gateway_warms_by_default(tmp_path):
    """A config that does not mention warmup_sessions still warms."""
    from cyrrus.gateway import Gateway

    cfg = {
        "gateway": {
            "host": "127.0.0.1", "port": 0, "mode": "inject",
            "session": "default", "fail_open": True, "force_model": None,
            "api_key_env": None, "upstream_timeout": 60.0,
        },
        "provider": {"base_url": None, "model": None, "api_key_env": None,
                     "service": None},
        "memory": {"db_path": str(tmp_path / "gw.db"),
                   "max_facts_per_session": 50},
        "context": {"max_context_tokens": 4000,
                    "slides_path": "definitely-missing-slides.json"},
    }
    gw = Gateway(cfg)
    loop_thread = gw._loop_thread
    try:
        assert gw.warmup_thread is not None
        gw.warmup_thread.join(timeout=10)
    finally:
        gw.close()
    assert not loop_thread.is_alive()
