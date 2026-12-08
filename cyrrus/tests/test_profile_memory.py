"""M3.3 profile memory: a small set of stable facts is always considered.

Generic questions ("tell me about myself") share no tokens with stored fact
keys, so BM25 finds nothing and the model answers blind. Profile facts —
stable identity keys — are injected every turn within a small budget,
regardless of query overlap. Everything else about retrieval is unchanged.
"""
import pytest

from cyrrus.config import validate_config
from cyrrus.dashboard_api import trace_reason
from cyrrus.data import Slide
from cyrrus.memory import DEFAULT_PROFILE_KEYS, MemoryVault
from cyrrus.projector import Projector
from cyrrus.trace import Trace


async def _seed(vault, session="s"):
    await vault.upsert(session, "user_name", "Ada Lovelace", 3)
    await vault.upsert(session, "user_location", "London", 1)
    await vault.upsert(session, "user_preference", "dark mode", 2)
    await vault.upsert(session, "user_trip", "plan a trip to Rome", 5)


def _keys(slides):
    return {s.id[len("mem_"):] for s in slides if s.id.startswith("mem_")}


@pytest.mark.asyncio
async def test_generic_query_injects_profile_facts(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "p.db"))
    await _seed(vault)
    slides = await vault.retrieve("s", "tell me about myself", limit=5)

    keys = _keys(slides)
    assert {"user_name", "user_location", "user_preference"} <= keys
    # Episodic facts still need lexical overlap; the trip plan stays out.
    assert "user_trip" not in keys
    profile = [s for s in slides if getattr(s, "is_profile", False)]
    assert {s.id for s in profile} == {
        "mem_user_name", "mem_user_location", "mem_user_preference"}


@pytest.mark.asyncio
async def test_profile_facts_are_not_duplicated_when_ranked(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "p.db"))
    await _seed(vault)
    slides = await vault.retrieve("s", "where do I live?", limit=5)

    ids = [s.id for s in slides]
    assert ids.count("mem_user_location") == 1
    located = [s for s in slides if s.id == "mem_user_location"][0]
    assert located.is_profile is True


@pytest.mark.asyncio
async def test_profile_respects_supersession(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "p.db"))
    await vault.upsert("s", "user_location", "Lisbon", 1)
    await vault.upsert("s", "user_location", "Porto", 1)

    slides = await vault.retrieve("s", "tell me about myself", limit=5)
    values = [s.content for s in slides if s.id == "mem_user_location"]
    assert values == ["Fact: Porto"]


@pytest.mark.asyncio
async def test_profile_disabled_by_empty_keys(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "p.db"), profile_keys=[])
    await _seed(vault)
    slides = await vault.retrieve("s", "tell me about myself", limit=5)
    assert slides == []


@pytest.mark.asyncio
async def test_profile_max_facts_bounds_injection(tmp_path):
    vault = MemoryVault(
        db_path=str(tmp_path / "p.db"), profile_max_facts=2
    )
    await _seed(vault)
    slides = await vault.retrieve("s", "tell me about myself", limit=5)
    profile = [s for s in slides if s.is_profile]
    assert len(profile) == 2


@pytest.mark.asyncio
async def test_profile_max_tokens_bounds_injection(tmp_path):
    vault = MemoryVault(
        db_path=str(tmp_path / "p.db"), profile_max_tokens=5
    )
    await _seed(vault)
    slides = await vault.retrieve("s", "tell me about myself", limit=5)
    profile = [s for s in slides if s.is_profile]
    assert sum(s.tokens for s in profile) <= 5


@pytest.mark.asyncio
async def test_profile_trace_reason(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "p.db"))
    await _seed(vault)
    trace = Trace(session_id="s")
    await vault.retrieve("s", "tell me about myself", limit=5, trace=trace)

    candidates = {
        c["id"]: c for c in trace.to_dict()["candidates"]
    }
    assert candidates["user_name"]["included"]
    assert candidates["user_name"]["reason"] == "profile"
    # The unranked episodic fact must not appear as a candidate at all.
    assert "user_trip" not in candidates


@pytest.mark.asyncio
async def test_profile_isolated_per_session(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "p.db"))
    await _seed(vault, session="alice")
    await vault.upsert("bob", "user_name", "Bob", 1)

    alice = await vault.retrieve("alice", "tell me about myself", limit=5)
    bob = await vault.retrieve("bob", "tell me about myself", limit=5)

    assert "Ada Lovelace" in " ".join(s.content for s in alice)
    assert all("Bob" not in s.content for s in alice)
    assert [s.id for s in bob] == ["mem_user_name"]


@pytest.mark.asyncio
async def test_profile_custom_keys(tmp_path):
    vault = MemoryVault(
        db_path=str(tmp_path / "p.db"), profile_keys=["user_pet"]
    )
    await vault.upsert("s", "user_pet", "cat named Miso", 4)
    await vault.upsert("s", "user_name", "Ada", 1)

    slides = await vault.retrieve("s", "hello there", limit=5)
    assert [s.id for s in slides] == ["mem_user_pet"]
    assert slides[0].is_profile is True


@pytest.mark.asyncio
async def test_projector_generic_question_gets_profile(tmp_path):
    async def llm(messages):
        return "ok"

    bot = Projector.minimal(
        llm_call=llm, memory_db_path=str(tmp_path / "p.db")
    )
    await bot.memory.upsert("s", "user_name", "Ada Lovelace", 3)
    await bot.memory.upsert("s", "user_location", "London", 1)

    context, trace = await bot.build_context("tell me about myself", "s")
    assert "name" in context and "Ada Lovelace" in context
    assert "profile" in context


def test_slide_is_profile_defaults_false():
    slide = Slide(id="x", type="memory", content="c", tokens=1, priority=1)
    assert slide.is_profile is False


def test_config_accepts_profile_settings():
    cfg = validate_config({"memory": {
        "profile_keys": ["user_name", "user_pet"],
        "profile_max_facts": 4,
        "profile_max_tokens": 60,
    }})
    assert cfg["memory"]["profile_keys"] == ["user_name", "user_pet"]
    assert cfg["memory"]["profile_max_facts"] == 4
    assert cfg["memory"]["profile_max_tokens"] == 60
    with pytest.raises(ValueError):
        validate_config({"memory": {"profile_keys": "user_name"}})
    with pytest.raises(ValueError):
        validate_config({"memory": {"profile_max_facts": -1}})


def test_dashboard_trace_reason_knows_profile():
    assert trace_reason("profile") == "profile"
    assert "profile" in __import__(
        "cyrrus.dashboard_api", fromlist=["TRACE_REASONS"]
    ).TRACE_REASONS


def test_default_profile_keys_cover_brief():
    # name, location, role, preferences — the brief's M3.3 list.
    assert {"user_name", "user_location", "user_job",
            "user_workplace", "user_preference"} <= set(DEFAULT_PROFILE_KEYS)
