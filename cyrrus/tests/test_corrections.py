"""A correction must retire the fact it corrects, even under a different key.

Measured failure this covers: devtools/bench/bench.py scenario
``correction_different_key`` stores ``user_preference=likes pizza`` then
``user_disliked_food=no longer likes pizza``; the probe "what food do I like?"
injected both, so the user's own correction was contradicted in context
(stale_leak 1 in bench_results.json).

The retirement is a supersession, not a delete: the old row keeps its history
and gains ``invalid_at``, so the dashboard's timeline and export still show it.
"""

import pytest

from cyrrus.memory import MemoryVault


async def _facts(vault, session="s", include_superseded=False):
    rows = await vault.export_facts(session, include_superseded=include_superseded)
    return {row["key"]: row for row in rows}


@pytest.mark.asyncio
async def test_correction_retires_fact_stored_under_another_key(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "correction.db"))

    await vault.upsert("s", "user_preference", "likes pizza", 2)
    await vault.upsert("s", "user_disliked_food", "no longer likes pizza", 4)

    active = await _facts(vault)
    assert set(active) == {"user_disliked_food"}, (
        "the corrected fact must not stay active: %r" % (sorted(active),)
    )

    history = await _facts(vault, include_superseded=True)
    assert "user_preference" in history, "the retired fact must stay in history"
    assert history["user_preference"]["invalid_at"] is not None, (
        "the retired fact must be marked invalid, never deleted"
    )


@pytest.mark.asyncio
async def test_correction_about_another_subject_retires_nothing(tmp_path):
    """'no longer likes sushi' says nothing about pizza."""
    vault = MemoryVault(db_path=str(tmp_path / "correction_guard.db"))

    await vault.upsert("s", "user_preference", "likes pizza", 2)
    await vault.upsert("s", "user_disliked_food", "no longer likes sushi", 4)

    active = await _facts(vault)
    assert set(active) == {"user_preference", "user_disliked_food"}, (
        "an unrelated correction must not retire an existing fact: %r"
        % (sorted(active),)
    )


@pytest.mark.asyncio
async def test_statement_without_a_correction_cue_retires_nothing(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "correction_cue.db"))

    await vault.upsert("s", "user_preference", "likes pizza", 2)
    await vault.upsert("s", "user_note", "the pizza oven is broken", 5)

    active = await _facts(vault)
    assert set(active) == {"user_preference", "user_note"}, (
        "a plain statement must not retire anything: %r" % (sorted(active),)
    )


@pytest.mark.asyncio
async def test_correction_does_not_touch_other_sessions(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "correction_sessions.db"))

    await vault.upsert("alice", "user_preference", "likes pizza", 2)
    await vault.upsert("bob", "user_disliked_food", "no longer likes pizza", 4)

    alice = await _facts(vault, session="alice")
    assert set(alice) == {"user_preference"}, (
        "another session's fact must never be retired: %r" % (sorted(alice),)
    )


@pytest.mark.asyncio
async def test_same_key_supersession_still_works(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "correction_same_key.db"))

    await vault.upsert("s", "user_location", "Porto", 1)
    await vault.upsert("s", "user_location", "Lisbon", 1)

    active = await _facts(vault)
    assert set(active) == {"user_location"}
    assert active["user_location"]["value"] == "Lisbon"


# --- spoken corrections -----------------------------------------------------
#
# "I no longer like pizza" extracts *no fact* under the regex tier, so the
# upsert-time retirement in SQLiteBackend never ran and "likes pizza" stayed
# active forever.  The vault now offers ``retire_by_text`` and the projector
# calls it on the raw turn before upserting extracted facts.


@pytest.mark.asyncio
async def test_spoken_correction_retires_fact_when_nothing_is_extracted(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "spoken.db"))

    await vault.upsert("s", "user_preference", "likes pizza", 2)
    retired = await vault.retire_by_text("s", "I no longer like pizza")

    assert retired == 1
    active = await _facts(vault)
    assert set(active) == set(), "the corrected fact must not stay active"
    history = await _facts(vault, include_superseded=True)
    assert history["user_preference"]["invalid_at"] is not None


@pytest.mark.asyncio
async def test_spoken_correction_matches_word_forms(tmp_path):
    """"likes olives" vs "like olives" — stemming must bridge the forms."""
    vault = MemoryVault(db_path=str(tmp_path / "spoken_forms.db"))

    await vault.upsert("s", "user_preference", "likes olives", 2)
    retired = await vault.retire_by_text("s", "I don't like olives anymore")

    assert retired == 1
    assert set(await _facts(vault)) == set()


@pytest.mark.asyncio
async def test_spoken_correction_unrelated_subject_retires_nothing(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "spoken_guard.db"))

    await vault.upsert("s", "user_preference", "likes pizza", 2)
    retired = await vault.retire_by_text("s", "I no longer like sushi")

    assert retired == 0
    assert set(await _facts(vault)) == {"user_preference"}


@pytest.mark.asyncio
async def test_spoken_correction_requires_a_cue(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "spoken_cue.db"))

    await vault.upsert("s", "user_preference", "likes pizza", 2)
    retired = await vault.retire_by_text("s", "pizza is my favorite food")

    assert retired == 0
    assert set(await _facts(vault)) == {"user_preference"}


@pytest.mark.asyncio
async def test_spoken_correction_question_retires_nothing(tmp_path):
    """Asking *about* a correction is not making one."""
    vault = MemoryVault(db_path=str(tmp_path / "spoken_q.db"))

    await vault.upsert("s", "user_preference", "likes pizza", 2)
    retired = await vault.retire_by_text(
        "s", "why did you say I no longer like pizza?"
    )

    assert retired == 0
    assert set(await _facts(vault)) == {"user_preference"}


@pytest.mark.asyncio
async def test_spoken_correction_is_per_session(tmp_path):
    vault = MemoryVault(db_path=str(tmp_path / "spoken_sessions.db"))

    await vault.upsert("alice", "user_preference", "likes pizza", 2)
    await vault.upsert("bob", "user_preference", "likes pizza", 2)
    retired = await vault.retire_by_text("alice", "I no longer like pizza")

    assert retired == 1
    assert set(await _facts(vault, session="alice")) == set()
    assert set(await _facts(vault, session="bob")) == {"user_preference"}


@pytest.mark.asyncio
async def test_projector_retires_on_spoken_correction_end_to_end(tmp_path):
    """The full path: user text -> extractor -> retire_by_text -> upsert."""
    from cyrrus.projector import Projector

    async def llm(messages):
        return "ok"

    bot = Projector({"core_lamp": {"content": "You are helpful."}},
                    llm_call=llm, memory_db_path=str(tmp_path / "p.db"))
    try:
        await bot.memory.upsert("s", "user_preference", "likes pizza", 2)
        await bot.record_turn("s", "I no longer like pizza", "noted")

        active = await _facts(bot.memory, session="s")
        assert "user_preference" not in active, (
            "the spoken correction must retire the stale fact: %r"
            % (sorted(active),)
        )
        # The negation itself is remembered as a dislike fact.
        assert active.get("user_dislike", {}).get("value") == "pizza"
    finally:
        await bot.aclose()


@pytest.mark.asyncio
async def test_projector_reaffirmed_fact_is_not_retired_by_its_own_cue(tmp_path):
    """"actually I live in Porto" carries the cue "actually"; the fact it
    writes must survive — retirement runs before the upsert."""
    from cyrrus.projector import Projector

    async def llm(messages):
        return "ok"

    bot = Projector({"core_lamp": {"content": "You are helpful."}},
                    llm_call=llm, memory_db_path=str(tmp_path / "p2.db"))
    try:
        await bot.memory.upsert("s", "user_location", "Porto", 1)
        await bot.record_turn("s", "actually I live in Porto", "got it")

        active = await _facts(bot.memory, session="s")
        assert active.get("user_location", {}).get("value") == "Porto"
    finally:
        await bot.aclose()


# --- extractor: negated preferences become dislike facts --------------------

@pytest.mark.asyncio
async def test_extractor_stores_dislike_facts():
    from cyrrus.extractor import (
        _reset_for_tests,
        configure_fact_extractor,
        extract_facts,
    )

    _reset_for_tests()
    try:
        configure_fact_extractor("regex")
        assert await extract_facts("I don't like olives") == {
            "user_dislike": "olives"
        }
        assert await extract_facts("I no longer like pizza") == {
            "user_dislike": "pizza"
        }
        assert await extract_facts("I hate olives") == {"user_dislike": "olives"}
        # A plain like is still a preference, not a dislike.
        facts = await extract_facts("I like pizza")
        assert facts.get("user_preference") == "pizza"
        assert "user_dislike" not in facts
    finally:
        _reset_for_tests()
