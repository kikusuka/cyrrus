import pytest
from cyrrus import Projector


@pytest.mark.asyncio
async def test_max_memory_facts_cap(tmp_path):
    """
    Test that max_memory_facts limits the number of injected ranked facts.
    With max_memory_facts=1, only 1 ranked fact should be injected even if
    more are stored. Profile facts have their own caps (profile_max_facts)
    and are exempt from max_memory_facts.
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
        max_memory_facts=1,
        memory_db_path=str(tmp_path / "cap_test.db"),
    )

    # Extract facts across turns: user_name and user_location are profile
    # keys; user_trip is not.
    await bot.process("my name is Alice", session_id="cap_test")
    await bot.flush()
    await bot.process("I live in Paris", session_id="cap_test")
    await bot.flush()
    await bot.memory.upsert("cap_test", "user_trip", "Rome", 1)

    # Query for name - profile facts are injected regardless of the ranked
    # cap; ranked facts are capped at 1.
    await bot.process("what's my name?", session_id="cap_test")

    system_msg = systems[2]
    profile_count = system_msg.count("About the user (profile):")
    ranked_count = system_msg.count("About the user:")
    assert profile_count == 2, f"Expected 2 profile facts, got {profile_count}"
    assert ranked_count <= 1, f"Expected at most 1 ranked fact, got {ranked_count}"


@pytest.mark.asyncio
async def test_max_memory_tokens_cap(tmp_path):
    """
    Test that max_memory_tokens limits the total tokens of injected facts.
    With max_memory_tokens=5, only facts that fit in 5 tokens should be injected.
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
        max_memory_facts=10,
        max_memory_tokens=5,
        memory_db_path=str(tmp_path / "token_cap_test.db"),
    )

    # Extract a fact
    await bot.process("my name is Alice", session_id="token_cap")
    await bot.flush()

    # Query - should inject only what fits in 5 tokens
    await bot.process("what's my name?", session_id="token_cap")
    
    # Should have the fact (Alice is 1 token, fits in 5)
    assert "Alice" in systems[1], "Should have extracted name fact"
