"""Tests for optional LLM consolidation (M3.4).

Consolidation is OFF by default: heuristics (supersession, spoken-correction
retirement, topic expiry) remain the pipeline. When enabled, the configured
model proposes add/update/delete/noop per new fact; malformed output and
call failures fall back to plain storage — never to data loss.
"""
import os

import pytest

from cyrrus.consolidation import (
    LLMConsolidator,
    build_consolidation_prompt,
    parse_decisions,
)
from cyrrus.projector import Projector


# --------------------------------------------------------------------------- #
# parse_decisions
# --------------------------------------------------------------------------- #
def test_parse_plain_json_lines():
    text = (
        '{"new_key": "user_dislike", "action": "delete", '
        '"target_key": "user_preference", "reason": "contradicts"}\n'
        '{"new_key": "user_hobby", "action": "add", "target_key": null}\n'
    )
    decisions = parse_decisions(text)
    assert [d["action"] for d in decisions] == ["delete", "add"]
    assert decisions[0]["target_key"] == "user_preference"
    assert decisions[1]["target_key"] is None


def test_parse_fenced_block_and_prose():
    text = (
        "Here are my decisions:\n```json\n"
        '{"new_key": "a", "action": "noop"}\n'
        '{"new_key": "b", "action": "update", "target_key": "c"}\n'
        "```\nHope that helps."
    )
    decisions = parse_decisions(text)
    assert [(d["new_key"], d["action"]) for d in decisions] == [
        ("a", "noop"),
        ("b", "update"),
    ]


def test_parse_drops_malformed():
    text = (
        "not json at all\n"
        '{"new_key": "a", "action": "explode"}\n'
        '{"action": "add"}\n'
        '{"new_key": "b", "action": "add"}\n'
    )
    decisions = parse_decisions(text)
    assert [d["new_key"] for d in decisions] == ["b"]
    assert parse_decisions("") == []
    assert parse_decisions(None) == []


def test_prompt_lists_new_and_candidates():
    messages = build_consolidation_prompt(
        {"user_dislike": "pizza"},
        [{"key": "user_preference", "value": "likes pizza", "score": 1.0}],
    )
    assert messages[0]["role"] == "system"
    assert "user_dislike = pizza" in messages[1]["content"]
    assert "user_preference = likes pizza" in messages[1]["content"]


# --------------------------------------------------------------------------- #
# LLMConsolidator
# --------------------------------------------------------------------------- #
async def test_consolidator_returns_parsed_decisions():
    async def fake_llm(messages):
        return '{"new_key": "k", "action": "delete", "target_key": "t"}'

    cons = LLMConsolidator(fake_llm)
    decisions = await cons.decide({"k": "v"}, [])
    assert decisions == [
        {"new_key": "k", "action": "delete", "target_key": "t",
         "reason": ""}
    ]


async def test_consolidator_fails_open_on_error():
    async def bad_llm(messages):
        raise RuntimeError("endpoint down")

    cons = LLMConsolidator(bad_llm)
    assert await cons.decide({"k": "v"}, []) == []


async def test_consolidator_rejects_sync_callable():
    with pytest.raises(TypeError):
        LLMConsolidator(lambda m: "x")


# --------------------------------------------------------------------------- #
# Projector integration
# --------------------------------------------------------------------------- #
class FakeConsolidator:
    def __init__(self, decisions):
        self.decisions = decisions
        self.calls = []

    async def decide(self, new_facts, candidates):
        self.calls.append({"new_facts": dict(new_facts),
                           "candidates": list(candidates)})
        return self.decisions


def _bot(tmp_path, consolidator, extractor):
    async def llm(messages):
        return "ok"

    return Projector.minimal(
        llm_call=llm,
        memory_db_path=os.path.join(str(tmp_path), "cons.db"),
        fact_extractor=extractor,
        consolidation=consolidator,
    )


async def _active_keys(bot, sid):
    rows = await bot.memory.export_facts(sid)
    return {r["key"] for r in rows}


async def test_consolidation_off_by_default(tmp_path):
    calls = []

    async def llm(messages):
        calls.append(messages)
        return "ok"

    async def ext(text):
        return {"user_hobby": "chess"}

    bot = Projector.minimal(
        llm_call=llm,
        memory_db_path=os.path.join(str(tmp_path), "off.db"),
        fact_extractor=ext,
    )
    assert bot._consolidator is None
    await bot.process("I play chess", session_id="s", wait_for_extraction=True)
    # Only the chat call happened; nothing asked for consolidation decisions.
    assert len(calls) == 1
    assert "user_hobby" in await _active_keys(bot, "s")


async def test_noop_drops_new_fact(tmp_path):
    cons = FakeConsolidator(
        [{"new_key": "user_hobby", "action": "noop",
          "target_key": None, "reason": "dup"}]
    )

    async def ext(text):
        return {"user_hobby": "chess"}

    bot = _bot(tmp_path, cons, ext)
    await bot.process("I play chess", session_id="s", wait_for_extraction=True)
    assert "user_hobby" not in await _active_keys(bot, "s")
    assert cons.calls and cons.calls[0]["new_facts"] == {"user_hobby": "chess"}


async def test_delete_retires_target_but_keeps_history(tmp_path):
    cons = FakeConsolidator(
        [{"new_key": "user_dislike", "action": "delete",
          "target_key": "user_preference", "reason": "contradicts"}]
    )

    async def ext(text):
        if "dislike" in text:
            return {"user_dislike": "pizza"}
        return {"user_preference": "likes pizza"}

    bot = _bot(tmp_path, cons, ext)
    sid = "s"
    await bot.process("I like pizza", session_id=sid, wait_for_extraction=True)
    assert "user_preference" in await _active_keys(bot, sid)

    await bot.process("dislike pizza now", session_id=sid,
                      wait_for_extraction=True)
    keys = await _active_keys(bot, sid)
    assert "user_preference" not in keys          # retired, not deleted
    assert "user_dislike" in keys                 # new fact still stored
    # History keeps the retired row (supersession, never silent delete).
    hist = await bot.memory.get_fact_history(sid, "user_preference")
    assert hist and hist[-1].get("invalid_at")


async def test_update_stores_under_existing_key(tmp_path):
    cons = FakeConsolidator(
        [{"new_key": "user_location_detail", "action": "update",
          "target_key": "user_location", "reason": "same fact"}]
    )

    async def ext(text):
        if "detail" in text:
            return {"user_location_detail": "Porto, Portugal"}
        return {"user_location": "Porto"}

    bot = _bot(tmp_path, cons, ext)
    sid = "s"
    await bot.process("I live in Porto", session_id=sid, wait_for_extraction=True)
    await bot.process("location detail Porto Portugal", session_id=sid,
                      wait_for_extraction=True)
    keys = await _active_keys(bot, sid)
    assert "user_location_detail" not in keys
    assert "user_location" in keys
    hist = await bot.memory.get_fact_history(sid, "user_location")
    assert any(v.get("value") == "Porto, Portugal" for v in hist)


async def test_consolidator_failure_stores_normally(tmp_path):
    class Exploding:
        async def decide(self, new_facts, candidates):
            raise RuntimeError("model exploded")

    async def ext(text):
        return {"user_hobby": "chess"}

    bot = _bot(tmp_path, Exploding(), ext)
    await bot.process("I play chess", session_id="s", wait_for_extraction=True)
    assert "user_hobby" in await _active_keys(bot, "s")


async def test_candidates_are_related_existing_facts(tmp_path):
    cons = FakeConsolidator(
        [{"new_key": "user_dislike", "action": "add",
          "target_key": None, "reason": ""}]
    )

    async def ext(text):
        if "dislike" in text:
            return {"user_dislike": "pizza"}
        return {"user_preference": "likes pizza"}

    bot = _bot(tmp_path, cons, ext)
    sid = "s"
    await bot.process("I like pizza", session_id=sid, wait_for_extraction=True)
    await bot.process("dislike pizza now", session_id=sid,
                      wait_for_extraction=True)
    # Second call's candidates should surface the stored pizza preference.
    assert len(cons.calls) == 2
    cand_keys = {c["key"] for c in cons.calls[1]["candidates"]}
    assert "user_preference" in cand_keys


def test_config_consolidation_default_and_validation(tmp_path):
    from cyrrus.config import DEFAULTS, validate_config

    assert DEFAULTS["memory"]["consolidation"] is False
    ok = validate_config({"memory": {"consolidation": True}})
    assert ok["memory"]["consolidation"] is True
    ok = validate_config({"memory": {"consolidation": "llm"}})
    assert ok["memory"]["consolidation"] == "llm"
    with pytest.raises(ValueError):
        validate_config({"memory": {"consolidation": 42}})
