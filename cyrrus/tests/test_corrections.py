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
