import pytest
from cyrrus import Projector


@pytest.mark.asyncio
async def test_memory_facts_injected_into_system_message(tmp_path):
    """
    Test that memory facts are injected into the system message.
    
    Turn 1: "my name is Alice" - should extract and store the fact
    Turn 2: "what's my name?" - system message should contain "Alice"
    Turn 3: "tell me a joke about bananas" - the profile fact "Alice" is still
        sent (M3.3: stable identity facts are always considered, labelled
        "About the user (profile)"), while an episodic fact with no lexical
        overlap stays out.
    """
    config = {
        "core_lamp": {"content": "You are helpful."},
    }
    systems = []

    async def llm(messages):
        systems.append(messages[0]["content"])
        return "ok"

    bot = Projector(
        config,
        llm_call=llm,
        memory_db_path=str(tmp_path / "memory_injection.db"),
    )

    # Turn 1: extract fact, plus an episodic fact that is not a profile key
    await bot.process("my name is Alice", session_id="memory_test")
    await bot.memory.upsert(
        "memory_test", "user_trip", "plan a trip to Rome", 5
    )
    # Wait for shadow extraction to complete
    import asyncio
    await asyncio.sleep(0.2)

    # Turn 2: query that should retrieve the fact
    await bot.process("what's my name?", session_id="memory_test")
    assert "Alice" in systems[1], "Turn 2: system message should contain Alice"

    # Turn 3: unrelated query - the profile fact is still sent (M3.3), the
    # episodic fact is not.
    await bot.process("tell me a joke about bananas", session_id="memory_test")
    assert "Alice" in systems[2], (
        "Turn 3: profile fact should still be injected on an unrelated query"
    )
    assert "(profile)" in systems[2], (
        "Turn 3: profile facts must be labelled as such"
    )
    assert "Rome" not in systems[2], (
        "Turn 3: episodic fact should NOT be injected on an unrelated query"
    )
