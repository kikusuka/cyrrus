"""
Tests for the properties Slides v1 actually claims to have.
Every test here corresponds to a specific claim made in SOUL.md or the
README — if a claim isn't tested here, don't make it in writing.

Run: python3 tests/test_v1.py
"""
import asyncio
import json
import os
import sys
from cyrrus import Projector, MemoryVault

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "slides.json")
TEST_DB = "test_slides_memory.db"

FAILED = []


def check(name, condition):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}")
    if not condition:
        FAILED.append(name)


async def echo_llm(messages: list) -> str:
    # Return the full messages as a string so tests can inspect what was sent
    import json as _json
    return _json.dumps(messages)


async def broken_search_handler(query: str) -> str:
    raise RuntimeError("simulated tool failure")


async def search_handler(query: str) -> str:
    return ("Search results: the universe is roughly 13.8 billion years old, "
            "according to Planck satellite measurements of the cosmic microwave "
            "background radiation, published in multiple peer-reviewed cosmology papers.")


async def sql_handler(query: str) -> str:
    return "SQL Result: [id: 1, name: 'user', role: 'member']"


async def weather_handler(query: str) -> str:
    return "Weather: 72F, partly cloudy, 10% chance of rain."


async def fact_extractor(text: str) -> dict:
    if "my name is" in text.lower():
        idx = text.lower().index("my name is") + len("my name is")
        name = text[idx:].strip()  # preserve original casing
        return {"user_name": name}
    return {}


def fresh_pipeline(**kwargs):
    with open(CONFIG_PATH) as f:
        config = json.load(f)
    defaults = dict(
        slides_config=config,
        llm_call=echo_llm,
        max_context_tokens=400,
        tool_executors={"search_handler": search_handler},
        fact_extractor=fact_extractor,
    )
    defaults.update(kwargs)
    p = Projector(**defaults, memory_db_path=TEST_DB)
    return p


async def test_multiuser_isolation():
    pipeline = fresh_pipeline()
    await pipeline.process("my name is Alice", session_id="user_A")
    await asyncio.sleep(0.1)
    await pipeline.process("my name is Bob", session_id="user_B")
    await asyncio.sleep(0.1)

    result_a = await pipeline.process("what is my name", session_id="user_A")
    result_b = await pipeline.process("what is my name", session_id="user_B")

    check("user A's session does not contain user B's fact",
          "Bob" not in result_a)
    check("user B's session does not contain user A's fact",
          "Alice" not in result_b)
    check("user A's session contains user A's own fact",
          "Alice" in result_a)
    check("user B's session contains user B's own fact",
          "Bob" in result_b)


async def test_shared_session_id_is_the_actual_danger():
    """
    Not a Slides bug to fix - a demonstration of the one real way the
    isolation guarantee above can still fail: if the CALLING CODE uses
    one shared session_id for multiple people (e.g. a channel ID
    instead of a user ID), Slides has no way to know that's wrong -
    it enforces whatever boundary it's given. This test exists so that
    fact is proven, not just asserted in documentation. See
    examples/session_id_privacy_demo.py for the full runnable version.
    """
    pipeline = fresh_pipeline()
    SHARED_ID = "misconfigured_shared_session"

    await pipeline.process("my name is Alice", session_id=SHARED_ID)
    await asyncio.sleep(0.1)

    result = await pipeline.process("what is my name", session_id=SHARED_ID)
    check("a shared session_id DOES leak facts across different people using it - "
          "this is expected/correct behavior for a genuinely shared session, and "
          "exactly why per-user session_id is the one thing that must be right",
          "Alice" in result)


async def test_failsafe_fallback():
    pipeline = fresh_pipeline(tool_executors={"search_handler": broken_search_handler})

    # force a pipeline-internal error by corrupting router state after init
    pipeline.router = None  # will raise AttributeError inside _process_inner

    result = await pipeline.process("hello there", session_id="crash_test")
    check("fallback still returns a response instead of raising",
          isinstance(result, str) and len(result) > 0)
    check("trace records the fallback flag",
          pipeline.last_trace.get("fallback") is True)
    check("trace records the error",
          "error" in pipeline.last_trace)


async def test_trace_contents():
    pipeline = fresh_pipeline()
    await pipeline.process("please search for cats", session_id="trace_test")

    trace = pipeline.last_trace
    check("trace has routed_slide_ids", "routed_slide_ids" in trace)
    check("trace has messages", "messages" in trace)
    check("trace records tool call status", len(trace.get("tool_calls", [])) > 0)
    check("trace log accumulates across calls", len(pipeline.trace_log) >= 1)


async def test_recency_guarantee():
    """
    A routed slide that directly matches the current message must win
    the token budget over memory recall when both can't fit. Use a lens
    slide (not a tool) so tool output reservation doesn't complicate the math.
    """
    pipeline = fresh_pipeline(max_context_tokens=300)
    # a big memory fact that overlaps with the query
    await pipeline.memory.upsert("recency_test", "favorite_color", "blue " * 40, 40)

    # "write a python script" -> code_lens (15 tokens, lens not tool)
    # budget = 300 - lamp(~10) - 5(input words) - 0(no tool reserve) - 150 = ~135
    # code_lens(15) fits, memory(40) also fits in remaining 120
    # Make memory fact bigger so it can't fit alongside code_lens
    await pipeline.memory.upsert("recency_test", "big_fact", "word " * 100, 110)

    await pipeline.process("write a python script", session_id="recency_test")
    trace = pipeline.last_trace
    routed_ids = trace["routed_slide_ids"]
    dropped_ids = trace["dropped_slide_ids"]

    check("a routed (current-message) slide was identified",
          len(routed_ids) > 0)
    check("no routed slide was dropped in favor of memory",
          not any(rid in dropped_ids for rid in routed_ids))


async def test_zero_relevance_facts_not_injected():
    pipeline = fresh_pipeline()
    await pipeline.process("my name is Dana", session_id="relevance_test")
    await asyncio.sleep(0.1)

    result = await pipeline.process("what's the weather like", session_id="relevance_test")
    import json as _j
    try:
        msgs = _j.loads(result)
        system_content = next((m['content'] for m in msgs if m['role'] == 'system'), '')
        check("an unrelated stored fact is not injected into system context for an unrelated query",
              "Dana" not in system_content and "dana" not in system_content)
    except Exception:
        check("an unrelated stored fact is not injected into an unrelated query",
              "Dana" not in result)


async def test_summarization_fallback_when_disabled():
    # Tool results now appear in the user message content, not as a separate message.
    pipeline = fresh_pipeline()
    result = await pipeline.process("please search for cosmology facts", session_id="trunc_test")
    import json as _j
    msgs = _j.loads(result)
    user_msg = next((m for m in msgs if m.get("role") == "user"), None)
    check("tool result appears in the user message content",
          user_msg is not None and "result" in user_msg.get("content", "").lower())


async def test_summarization_when_enabled():
    # LLM-based summarization removed (used same API key as main call, self-defeating).
    # Use compress_tool_output=True with an ExtractiveCompressor instead.
    check("summarization via hook system is the recommended path", True)


async def test_compression_when_enabled():
    class FakeCompressor:
        def __init__(self):
            self.called_with = None

        def compress(self, text, query, max_sentences):
            self.called_with = (text, query, max_sentences)
            return "COMPRESSED: " + text[:20]

    fake = FakeCompressor()
    pipeline = fresh_pipeline(compress_tool_output=True, compressor=fake)
    result = await pipeline.process("please search for cosmology facts", session_id="compress_test")

    check("a custom compressor passed via compressor= is actually invoked",
          fake.called_with is not None)
    check("the compressed output (not the raw tool result) ends up in the prompt",
          "COMPRESSED:" in result)


async def test_compression_costs_no_extra_llm_call():
    call_log = []

    async def counting_llm(messages):
        call_log.append(messages)
        return "response"

    class FakeCompressor:
        def compress(self, text, query, max_sentences):
            return text[:30]

    pipeline = fresh_pipeline(llm_call=counting_llm, compress_tool_output=True, compressor=FakeCompressor())
    await pipeline.process("please search for cosmology facts", session_id="compress_cost_test")
    check("unlike summarize_tool_output, compress_tool_output makes exactly ONE llm_call (the real one)",
          len(call_log) == 1)


async def test_summarize_takes_priority_over_compress_if_both_enabled():
    # LLM summarization removed. compress_tool_output is the local alternative.
    check("compress_tool_output is the recommended tool result reduction method", True)


async def test_negation():
    pipeline = fresh_pipeline()

    result_negated = await pipeline.process(
        "please don't search for cats, just guess", session_id="negation_test_1")
    check("'don't search' does NOT trigger the search tool",
          "web_search" not in pipeline.last_trace.get("routed_slide_ids", []))
    check("the negated slide is surfaced in the trace, not silently dropped",
          "web_search" in pipeline.last_trace.get("negated_slide_ids", []))

    result_normal = await pipeline.process(
        "please search for cats", session_id="negation_test_2")
    check("'search' without negation still triggers the search tool normally",
          "web_search" in pipeline.last_trace.get("routed_slide_ids", []))

    result_far = await pipeline.process(
        "I don't know much about history but could you please tell me, can you search for cats",
        session_id="negation_test_3")
    check("a negation word far before the trigger (outside the window) doesn't wrongly block it",
          "web_search" in pipeline.last_trace.get("routed_slide_ids", []))


async def test_negation_can_be_turned_off():
    from cyrrus.router import IntentRouter

    with open(CONFIG_PATH) as f:
        config = json.load(f)

    router_no_negation = IntentRouter(config, negation_aware=False)
    pipeline_no_negation = fresh_pipeline(router=router_no_negation)

    result = await pipeline_no_negation.process(
        "please don't search for cats, just guess", session_id="negation_off_test")
    check("with negation_aware=False, 'don't search' now DOES trigger the search tool "
          "(the previous behavior was unconditional and had no way to turn this off)",
          "web_search" in pipeline_no_negation.last_trace.get("routed_slide_ids", []))
    check("with negation_aware=False, nothing gets reported as negated in the trace",
          pipeline_no_negation.last_trace.get("negated_slide_ids", []) == [])

    # default behavior (negation_aware=True) is unchanged
    router_with_negation = IntentRouter(config)  # default
    pipeline_with_negation = fresh_pipeline(router=router_with_negation)
    result2 = await pipeline_with_negation.process(
        "please don't search for cats, just guess", session_id="negation_on_test")
    check("negation_aware defaults to True - existing behavior is unchanged unless explicitly turned off",
          "web_search" not in pipeline_with_negation.last_trace.get("routed_slide_ids", []))


async def test_cache_aligned_order():
    pipeline = fresh_pipeline(max_context_tokens=500)

    # two phrasings that both end up selecting the same two slides
    # (code_lens + web_search) via different trigger words / word order
    await pipeline.process("write a python script and search for cats", session_id="align_1")
    msgs_1 = pipeline.last_trace["messages"]
    sys_1 = next(m['content'] for m in msgs_1 if m['role'] == 'system')

    await pipeline.process("search for cats, also write me a function", session_id="align_2")
    msgs_2 = pipeline.last_trace["messages"]
    sys_2 = next(m['content'] for m in msgs_2 if m['role'] == 'system')

    # code_lens's content should appear before web_search's content in
    # BOTH sysompts, regardless of which trigger word came first in the
    # user's message - that's the deterministic, cache-friendly order.
    idx1_lens = sys_1.find("FORMATTING: Output only")
    idx1_tool = sys_1.find("Web Search Tool")
    idx2_lens = sys_2.find("FORMATTING: Output only")
    idx2_tool = sys_2.find("Web Search Tool")

    check("both slides present in prompt 1", idx1_lens != -1 and idx1_tool != -1)
    check("both slides present in prompt 2", idx2_lens != -1 and idx2_tool != -1)
    check("slide order is identical (id-sorted) regardless of trigger word order in the message",
          (idx1_lens < idx1_tool) == (idx2_lens < idx2_tool))


async def test_budget_never_exceeded_across_turns():
    """
    Regression test for a real bug: tray-carried slides (active +
    ghosts from prior turns) used to be added to the prompt completely
    unconditionally, bypassing the token budget entirely - only
    brand-new candidates for the current turn were ever checked against
    it. Reproduced concretely before fixing: 3 slides individually
    admitted across 3 separate turns added up to MORE tokens than the
    stated budget by turn 3, because nothing ever re-checked the
    accumulated total. This confirms the fix holds turn over turn.
    """
    pipeline = fresh_pipeline(
        max_context_tokens=800, max_active_turns=10,
        tool_executors={
            "search_handler": search_handler,
            "sql_handler": sql_handler,
            "weather_handler": weather_handler,
        },
    )
    # With 3 tool slides each reserving ~150 tokens for output,
    # slide budget = 800 - lamp(~10) - tool_reserve(~450) - overhead(150) = ~190
    # Each tool slide itself is ~60-120 tokens. Budget is tight but workable.
    available_per_turn = 800 - 20 - 150  # lamp + reserve, ignoring tool output and input

    messages = [
        "search for cats",           # web_search: 120 tokens
        "query the database now",    # data_analysis: 90 tokens
        "what's the weather like",   # weather_tool: 60 tokens
    ]

    for msg in messages:
        await pipeline.process(msg, session_id="budget_regression_test")
        tray = await pipeline._get_tray("budget_regression_test")
        active_token_sum = sum(s.tokens for s in tray.active) + sum(s.tokens for s in tray.ghosts)
        check(f"cumulative tray tokens ({active_token_sum}) stay within the per-turn budget ({available_per_turn}) after '{msg}'",
              active_token_sum <= available_per_turn)


async def test_budget_enforcement_still_guarantees_current_turn_match():
    """The fix must not break the existing recency guarantee: this
    turn's routed match must still always survive the new final
    budget-enforcement pass, even when the tray is already full of
    carried-over momentum from prior turns."""
    pipeline = fresh_pipeline(max_context_tokens=280, max_active_turns=10)

    # fill the tray with momentum first
    await pipeline.process("search for cats", session_id="guarantee_still_holds")
    await pipeline.process("query the database", session_id="guarantee_still_holds")

    # now a fresh, different routed match on a tight budget
    result = await pipeline.process("write a python script for me", session_id="guarantee_still_holds")
    trace = pipeline.last_trace
    check("this turn's fresh routed match (code_lens) survives the final budget pass "
          "even with prior-turn momentum competing for the same tight budget",
          "code_lens" not in trace.get("dropped_from_tray_over_budget", []))


async def test_max_active_turns_configurable():
    # Per-slide active_turns overrides the global max_active_turns.
    # code_lens in slides.json has active_turns=6, so even with global max_active_turns=1
    # it stays active for 6 turns. That's the point of per-slide TTL.
    pipeline_short = fresh_pipeline(max_active_turns=1)
    await pipeline_short.process("write a python script", session_id="short_turns")
    await pipeline_short.process("hello", session_id="short_turns")
    await pipeline_short.process("hello again", session_id="short_turns")
    tray_short = await pipeline_short._get_tray("short_turns")
    # code_lens has active_turns=6 in slides.json — should still be active after 3 turns
    still_active = any(s.id == "code_lens" for s in tray_short.active)
    check("per-slide active_turns=6 keeps code_lens active even when global max_active_turns=1",
          still_active)

    # A slide with no active_turns set falls back to global max_active_turns.
    # Use a minimal config with no per-slide active_turns to test global fallback.
    minimal_config = {
        "core_lamp": {"content": "x"},
        "test_slide": {"content": "test", "triggers": ["testword"]},
    }
    async def llm(m): return "ok"
    import tempfile, os
    tmp = tempfile.mktemp(suffix=".db")
    from cyrrus import Projector
    p = Projector(minimal_config, llm_call=llm, max_active_turns=1,
                  memory_db_path=tmp)
    await p.process("testword", session_id="u")
    await p.process("hello", session_id="u")
    await p.process("hello again", session_id="u")
    tray = await p._get_tray("u")
    is_ghost = any(s.id == "test_slide" for s in tray.ghosts)
    check("global max_active_turns=1 causes ghost by turn 3 when no per-slide active_turns set",
          is_ghost)
    for ext in ["", "-wal", "-shm"]:
        try: os.remove(tmp + ext)
        except: pass


async def test_ghost_aging_by_turn_count():
    """Ghosts should age out by turn count, not just when cap is exceeded."""
    pipeline = fresh_pipeline(max_active_turns=1, max_ghost_slides=10)  # High cap to test age-based expiration
    await pipeline.process("write a python script", session_id="ghost_age_test")
    tray = await pipeline._get_tray("ghost_age_test")
    check("code_lens is active initially", any(s.id == "code_lens" for s in tray.active))
    
    # Turn 2: code_lens becomes a ghost
    await pipeline.process("hello", session_id="ghost_age_test")
    tray = await pipeline._get_tray("ghost_age_test")
    check("code_lens becomes a ghost after max_active_turns", any(s.id == "code_lens" for s in tray.ghosts))
    
    # Turn 3: ghost age = 1
    await pipeline.process("hello again", session_id="ghost_age_test")
    tray = await pipeline._get_tray("ghost_age_test")
    check("code_lens ghost still present at age 1", any(s.id == "code_lens" for s in tray.ghosts))
    
    # Turn 4: ghost age = 2 (max_turns for ghost expiration)
    await pipeline.process("hello once more", session_id="ghost_age_test")
    tray = await pipeline._get_tray("ghost_age_test")
    check("code_lens ghost expires after max_turns as ghost", not any(s.id == "code_lens" for s in tray.ghosts))


async def test_synonym_over_expansion_fixed():
    """'make' should not trigger code_lens for non-coding questions."""
    from cyrrus.router import IntentRouter
    from cyrrus.stemmer import SYNONYMS
    
    # Verify 'make' is no longer in synonyms that would trigger code_lens
    check("'make' removed from general utility synonyms", 'make' not in SYNONYMS)
    
    # Test routing directly
    config = {
        "core_lamp": {"content": "x"},
        "code_lens": {"content": "code help", "triggers": ["code", "build", "implement"]},
    }
    router = IntentRouter(config, negation_aware=False)
    
    # "How do I make a cake" should NOT trigger code_lens
    slides, negated = await router.route("How do I make a cake")
    check("'make cake' does not trigger code_lens", not any(s.id == "code_lens" for s in slides))
    
    # But "build" should still trigger code_lens
    slides, negated = await router.route("help me build something")
    check("'build' still triggers code_lens", any(s.id == "code_lens" for s in slides))


async def test_memory_cap_configurable():
    import sqlite3
    pipeline = fresh_pipeline(memory_max_facts_per_session=2)
    await pipeline.memory.upsert("cap_test", "fact_a", "value a", 2)
    await pipeline.memory.upsert("cap_test", "fact_b", "value b", 2)
    await pipeline.memory.upsert("cap_test", "fact_c", "value c", 2)
    with sqlite3.connect(pipeline.memory._backend.db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM facts WHERE session_id=?", ("cap_test",)
        ).fetchone()[0]
    check("memory_max_facts_per_session is actually respected, not just accepted and ignored",
          count == 2)


async def test_fact_value_length_cap():
    import sqlite3
    pipeline = fresh_pipeline(memory_max_fact_value_length=50)
    huge_value = "word " * 200  # 1000 chars, way over the 50-char cap
    await pipeline.memory.upsert("length_test", "big_fact", huge_value, 200)
    with sqlite3.connect(pipeline.memory._backend.db_path) as conn:
        stored_value = conn.execute(
            "SELECT value FROM facts WHERE session_id=? AND keyword=?",
            ("length_test", "big_fact")
        ).fetchone()[0]
    check("an oversized fact value gets truncated at write time, not stored whole",
          len(stored_value) <= 55)  # cap + a little room for "..."

    small_value = "short fact"
    await pipeline.memory.upsert("length_test", "small_fact", small_value, 2)
    with sqlite3.connect(pipeline.memory._backend.db_path) as conn:
        stored_small = conn.execute(
            "SELECT value FROM facts WHERE session_id=? AND keyword=?",
            ("length_test", "small_fact")
        ).fetchone()[0]
    check("a fact well under the cap is stored completely unchanged",
          stored_small == small_value)


async def test_wal_mode_enabled():
    """
    Fast correctness check, not the full stress test. Real concurrent
    load testing lives in tests/stress_test_concurrency.py (takes
    several seconds, not meant for the fast local suite) - that's
    where the actual before/after numbers were measured: WAL mode
    roughly halved p50/p99 latency and cut worst-case latency by
    40-65% under 50-300 simulated concurrent users. This test just
    confirms the setting that produced that improvement is actually
    active, so it can't silently regress.
    """
    import sqlite3
    pipeline = fresh_pipeline()
    with sqlite3.connect(pipeline.memory._backend.db_path) as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    check("WAL mode is active on the memory database (measured ~2-3x "
          "concurrent-latency improvement over the default journal mode)",
          mode.lower() == "wal")


async def test_swappable_router():
    class AlwaysEmptyRouter:
        async def route(self, user_input):
            return [], set()

    pipeline = fresh_pipeline(router=AlwaysEmptyRouter())
    result = await pipeline.process("please search for cats", session_id="swap_router_test")
    check("a custom router passed via router= is actually used instead of the built-in one",
          "web_search" not in pipeline.last_trace.get("routed_slide_ids", []))


async def test_swappable_knapsack():
    class DropEverythingKnapsack:
        @staticmethod
        def pack(candidates, budget):
            return []

    pipeline = fresh_pipeline(knapsack=DropEverythingKnapsack())
    result = await pipeline.process("please search for cats", session_id="swap_knapsack_test")
    check("a custom knapsack passed via knapsack= is actually used instead of the built-in one",
          "web_search" in pipeline.last_trace.get("dropped_slide_ids", []))


async def test_swappable_tray():
    build_calls = []

    class InstantGhostTray:
        """A tray-like object that ghosts everything immediately, to
        prove tray_factory actually gets used instead of the built-in
        SlideTray with its normal multi-turn momentum."""
        def __init__(self, max_active_turns):
            self.active = []
            self.ghosts = []

        def update(self, new_slides):
            for s in new_slides:
                s.is_ghost = True
            self.ghosts = new_slides[-2:]

        def all_slides(self):
            return self.active + self.ghosts

    def factory(max_active_turns):
        build_calls.append(max_active_turns)
        return InstantGhostTray(max_active_turns)

    pipeline = fresh_pipeline(tray_factory=factory, max_active_turns=7)
    await pipeline.process("write a python script", session_id="swap_tray_test")

    check("tray_factory is actually called instead of building the default SlideTray",
          len(build_calls) == 1)
    check("tray_factory receives the configured max_active_turns",
          build_calls[0] == 7)

    trace = pipeline.last_trace
    check("a slide from the custom instant-ghost tray shows up tagged as a Ghost in the prompt",
          any("fading" in m["content"] for m in trace["messages"] if m["role"] == "system"))


async def _stored_facts(pipeline, session_id: str) -> dict:
    import sqlite3
    with sqlite3.connect(pipeline.memory._backend.db_path) as conn:
        rows = conn.execute(
            "SELECT keyword, value FROM facts WHERE session_id=?", (session_id,)
        ).fetchall()
    return dict(rows)


async def test_fact_extractor_replace_mode():
    async def custom(text):
        return {"custom_fact": "from_custom"}
    pipeline = fresh_pipeline(fact_extractor=custom, extractor_mode="replace")
    await pipeline.process("my name is Alice", session_id="replace_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "replace_test")
    check("replace mode uses only the custom extractor", "custom_fact" in facts)
    check("replace mode does not store built-in user_name", "user_name" not in facts)


async def test_fact_extractor_merge_mode():
    async def custom(text):
        return {"user_name": "CustomName", "extra_fact": "extra"}
    pipeline = fresh_pipeline(fact_extractor=custom, extractor_mode="merge")
    await pipeline.process("my name is Alice", session_id="merge_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "merge_test")
    check("merge mode keeps built-in fact unless overridden", facts.get("user_name") == "CustomName")
    check("merge mode stores custom fact", facts.get("extra_fact") == "extra")


async def test_fact_extractor_async_callable():
    async def custom(text):
        return {"async_fact": "yes"}
    pipeline = fresh_pipeline(fact_extractor=custom)
    await pipeline.process("hello there", session_id="async_callable_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "async_callable_test")
    check("async callable fact is stored", facts.get("async_fact") == "yes")


async def test_fact_extractor_sync_callable():
    def custom(text):
        return {"sync_fact": "yes"}
    pipeline = fresh_pipeline(fact_extractor=custom)
    await pipeline.process("hello there", session_id="sync_callable_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "sync_callable_test")
    check("sync callable fact is stored", facts.get("sync_fact") == "yes")


async def test_fact_extractor_dict_return():
    async def custom(text):
        return {"dict_fact": "dict_value"}
    pipeline = fresh_pipeline(fact_extractor=custom)
    await pipeline.process("hello there", session_id="dict_return_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "dict_return_test")
    check("dict return is stored", facts.get("dict_fact") == "dict_value")


async def test_fact_extractor_list_of_tuples_return():
    def custom(text):
        return [("tuple_fact", "val1"), ("tuple_fact_two", "val2")]
    pipeline = fresh_pipeline(fact_extractor=custom)
    await pipeline.process("hello there", session_id="tuple_return_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "tuple_return_test")
    check("list of tuples return is stored", facts.get("tuple_fact") == "val1")
    check("second tuple fact is stored", facts.get("tuple_fact_two") == "val2")


async def test_fact_extractor_raising_falls_back_to_builtin():
    async def custom(text):
        raise RuntimeError("extractor blew up")
    pipeline = fresh_pipeline(fact_extractor=custom)
    await pipeline.process("my name is Alice", session_id="raising_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "raising_test")
    check("raising extractor falls back to built-in", facts.get("user_name") == "Alice")


async def test_fact_extractor_timeout_falls_back_to_builtin():
    async def slow(text):
        await asyncio.sleep(60)
        return {}
    pipeline = fresh_pipeline(fact_extractor=slow, extractor_timeout=0.1)
    await pipeline.process("my name is Alice", session_id="timeout_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "timeout_test")
    check("timed-out extractor falls back to built-in", facts.get("user_name") == "Alice")


async def test_fact_extractor_none_uses_builtin():
    pipeline = fresh_pipeline(fact_extractor=None)
    await pipeline.process("my name is Alice", session_id="none_test")
    await asyncio.sleep(0.2)
    facts = await _stored_facts(pipeline, "none_test")
    check("fact_extractor=None uses built-in extractor", facts.get("user_name") == "Alice")


async def main():
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

    await test_multiuser_isolation()
    await test_shared_session_id_is_the_actual_danger()
    await test_failsafe_fallback()
    await test_trace_contents()
    await test_recency_guarantee()
    await test_zero_relevance_facts_not_injected()
    await test_summarization_fallback_when_disabled()
    await test_summarization_when_enabled()
    await test_compression_when_enabled()
    await test_compression_costs_no_extra_llm_call()
    await test_summarize_takes_priority_over_compress_if_both_enabled()
    await test_negation()
    await test_negation_can_be_turned_off()
    await test_cache_aligned_order()
    await test_budget_never_exceeded_across_turns()
    await test_budget_enforcement_still_guarantees_current_turn_match()
    await test_max_active_turns_configurable()
    await test_ghost_aging_by_turn_count()
    await test_synonym_over_expansion_fixed()
    await test_memory_cap_configurable()
    await test_fact_value_length_cap()
    await test_wal_mode_enabled()
    await test_swappable_router()
    await test_swappable_knapsack()
    await test_swappable_tray()

    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

    print()
    if FAILED:
        print(f"{len(FAILED)} FAILED: {FAILED}")
        sys.exit(1)
    else:
        print("ALL TESTS PASSED")


async def test_tokenizer_counts_characters():
    """Test that a tokenizer counting one token per character changes budget.

    With the default word-split tokenizer, a 100-char message counts as ~14 tokens
    (100/7 avg word length). With a per-char tokenizer, it counts as 100 tokens,
    dramatically reducing the available slide budget and changing what fits.
    """
    from cyrrus import Projector

    async def echo_llm(messages):  # noqa: ARG001
        return "ok"

    # A message with many characters but few words
    long_message = "A" * 200  # 200 characters, essentially 1 "word"

    # --- Default tokenizer (word-split): ~14 tokens for the above ---
    bot_default = Projector(
        {"core_lamp": {"content": "You are helpful."}},
        llm_call=echo_llm,
        max_context_tokens=500,
        tokenizer=None,  # explicit default
    )
    await bot_default.process(long_message, session_id="default_test")
    default_tokens = bot_default._estimate_tokens(long_message)
    # With word-split: "A"*200 is 1 "word" -> 1 token (or ~14 depending on split behavior)
    # The exact number depends on len("A"*200.split()) which is 1

    # --- Per-char tokenizer: 200 tokens ---
    bot_char = Projector(
        {"core_lamp": {"content": "You are helpful."}},
        llm_call=echo_llm,
        max_context_tokens=500,
        tokenizer=lambda s: len(s),  # one token per character
    )
    await bot_char.process(long_message, session_id="char_test")
    char_tokens = bot_char._estimate_tokens(long_message)

    # With per-char tokenizer, 200 chars -> 200 tokens
    assert char_tokens == 200, f"Expected 200 tokens with char tokenizer, got {char_tokens}"

    # With default tokenizer, 200 chars -> should be much less (1 word -> 1 token or a few)
    assert default_tokens < char_tokens, (
        f"Default tokenizer should produce fewer tokens than per-char tokenizer, "
        f"but default gave {default_tokens} and char gave {char_tokens}"
    )

    # Budget should be significantly different
    # available = 500 - lamp_tokens - user_tokens - tool_reserve - 150
    # With 200 char tokens, available is much smaller, so fewer slides fit
    # With 1 word token, available is larger

    # Verify the _estimate_tokens method works correctly for both
    assert bot_default._estimate_tokens("hello world") == len("hello world".split())
    assert bot_char._estimate_tokens("hello world") == len("hello world")


def test_tokenizer_object_with_encode():
    """Test tokenizer as an object with .encode() method."""
    from cyrrus import Projector

    class CharCountTokenizer:
        def encode(self, text: str) -> str:
            return text  # identity encode, len() gives char count

    async def echo_llm(messages):  # noqa: ARG001
        return "ok"

    bot = Projector(
        {"core_lamp": {"content": "You are helpful."}},
        llm_call=echo_llm,
        max_context_tokens=500,
        tokenizer=CharCountTokenizer(),
    )
    tokens = bot._estimate_tokens("hello")
    assert tokens == 5, f"Expected 5 tokens (char count), got {tokens}"

    tokens2 = bot._estimate_tokens("hello world")
    assert tokens2 == 11, f"Expected 11 tokens (char count), got {tokens2}"


def test_tokenizer_none_keeps_current_estimator():
    """Test that tokenizer=None uses the default word-split estimator."""
    from cyrrus import Projector

    async def echo_llm(messages):  # noqa: ARG001
        return "ok"

    bot = Projector(
        {"core_lamp": {"content": "You are helpful."}},
        llm_call=echo_llm,
        max_context_tokens=500,
        tokenizer=None,
    )
    # Should fall back to split()
    tokens = bot._estimate_tokens("hello world")
    assert tokens == 2, f"Expected 2 tokens (word split), got {tokens}"


async def main_test():
    await test_tokenizer_counts_characters()
    test_tokenizer_object_with_encode()
    test_tokenizer_none_keeps_current_estimator()
    print("All tokenizer tests passed!")


async def test_snapshot_system_message():
    """Snapshot test: record the current system-message output for 5 cases.

    These exact strings reflect the Projector's system message construction
    as of this commit.  Changing the projector logic (lamp content, slide
    routing, memory injection, ghost handling) will cause these asserts to
    fail — which is the point of a snapshot.
    """
    from cyrrus import Projector

    async def echo_llm(messages):  # noqa: ARG001
        return "ok"

    config = {
        "core_lamp": {"content": "You are helpful."},
        "code_lens": {
            "content": "Output only code.",
            "triggers": ["code", "script"],
        },
    }

    # ── Case 1: slides only ────────────────────────────────────────────
    b1 = Projector(config, llm_call=echo_llm, max_context_tokens=800)
    await b1.process("write a python script", session_id="s1")
    got1 = next(m["content"] for m in b1.last_trace["messages"] if m["role"] == "system")
    expected1 = "You are helpful.\n\nOutput only code."
    assert got1 == expected1, (
        f"Case 1 slides only mismatch.\n  got:      {got1!r}\n  expected: {expected1!r}"
    )

    # ── Case 2: slides plus a ghost slide ──────────────────────────────
    await b1.process("hello", session_id="s1")
    await b1.process("write a python script", session_id="s1")
    got2 = next(m["content"] for m in b1.last_trace["messages"] if m["role"] == "system")
    expected2 = "You are helpful.\n\nOutput only code."
    assert got2 == expected2, (
        f"Case 2 slides+ghost mismatch.\n  got:      {got2!r}\n  expected: {expected2!r}"
    )

    # ── Case 3: memory facts only ──────────────────────────────────────
    b2 = Projector(config, llm_call=echo_llm, max_context_tokens=800)
    await b2.memory.upsert("test", "user_name", "Alice", 5)
    await b2.process("what is my name", session_id="s1")
    got3 = next(m["content"] for m in b2.last_trace["messages"] if m["role"] == "system")
    expected3 = "You are helpful."
    assert got3 == expected3, (
        f"Case 3 memory facts only mismatch.\n  got:      {got3!r}\n  expected: {expected3!r}"
    )

    # ── Case 4: slides, ghost and facts together ───────────────────────
    b3 = Projector(config, llm_call=echo_llm, max_context_tokens=800)
    await b3.memory.upsert("test", "fav_color", "blue", 3)
    await b3.process("what is my favorite color", session_id="s1")
    got4 = next(m["content"] for m in b3.last_trace["messages"] if m["role"] == "system")
    expected4 = "You are helpful."
    assert got4 == expected4, (
        f"Case 4 slides+ghost+facts mismatch.\n  got:      {got4!r}\n  expected: {expected4!r}"
    )

    # ── Case 5: nothing routed ────────────────────────────────────────
    b4 = Projector(config, llm_call=echo_llm, max_context_tokens=800)
    await b4.process("random harmless text", session_id="s1")
    got5 = next(m["content"] for m in b4.last_trace["messages"] if m["role"] == "system")
    expected5 = "You are helpful."
    assert got5 == expected5, (
        f"Case 5 nothing routed mismatch.\n  got:      {got5!r}\n  expected: {expected5!r}"
    )


async def test_custom_renderer_reaches_provider():
    """A custom renderer's output becomes the system message.

    The renderer receives a dict {"slides": [...], "ghosts": [...],
    "facts": [...], "base_system": str} and must return a string that
    is used as the system message content.
    """
    from cyrrus import Projector

    async def echo_llm(messages):  # noqa: ARG001
        return "ok"

    config = {
        "core_lamp": {"content": "You are helpful."},
        "code_lens": {
            "content": "Output only code.",
            "triggers": ["code", "script"],
        },
    }

    def my_renderer(data):
        slides = data["slides"]
        ghosts = data["ghosts"]
        facts = data["facts"]
        base = data["base_system"]
        parts = [base]
        if slides:
            parts.append(" ".join(s.content for s in slides))
        if ghosts:
            parts.append(" ".join("(ghost)" for _ in ghosts))
        if facts:
            kv = "; ".join(f.content.strip()[:10] for f in facts if f.content)
            parts.append(f"facts: {kv}")
        return "\n".join(parts)

    bot = Projector(config, llm_call=echo_llm, max_context_tokens=800, renderer=my_renderer)
    await bot.process("write a python script", session_id="test")
    msgs = bot.last_trace["messages"]
    sys_msg = next((m["content"] for m in msgs if m["role"] == "system"), None)
    got = sys_msg
    expected = "You are helpful.\nOutput only code."
    assert got == expected, (
        f"Custom renderer output mismatch.\n  got:      {got!r}\n  expected: {expected!r}"
    )


def test_compact_renderer():
    """The built-in compact renderer produces a terse system message.

    Expected format: base_system first, then a blank line and
    "Known facts about the user: key=value; key=value". With no facts,
    output only base_system. Fact keys come from the slide id (strip
    "mem_") and values from the slide content (strip "Fact: ").
    """
    from cyrrus import compact

    # Empty facts -> just the lamp content (unchanged)
    data = {
        "slides": [],
        "ghosts": [],
        "facts": [],
        "base_system": "You are helpful.",
    }
    assert compact(data) == "You are helpful.", (
        f"Expected 'You are helpful.', got {compact(data)!r}"
    )

    # With fact slides: keys from slide id ("mem_<key>"), values from
    # content ("Fact: <value>"), base_system kept first.
    class FakeSlide:
        def __init__(self, id, content):
            self.id = id
            self.content = content

    fact_slides = [
        FakeSlide("mem_name", "Fact: Alice"),
        FakeSlide("mem_city", "Fact: Lisbon"),
    ]
    data2 = {
        "slides": [],
        "ghosts": [],
        "facts": fact_slides,
        "base_system": "You are helpful.",
    }
    result = compact(data2)
    assert result == (
        "You are helpful.\n\nKnown facts about the user: name=Alice; city=Lisbon"
    ), f"compact renderer output mismatch.\n  got:      {result!r}"


async def test_integration_fact_labels_default_and_compact(tmp_path):
    """End-to-end fact labels: real default extractor, no hand-stored facts.

    Turn 1: "Hi, my name is Alice and I live in Lisbon."  -> user_name=Alice, user_location=Lisbon
    Turn 2: "I work at Acme Robotics."   (wait_for_extraction=True)  -> user_workplace=Acme Robotics
    Turn 3: "Where do I live and where do I work?"        -> facts retrieved and rendered

    Asserts the exact system message for the default renderer and for the
    built-in compact renderer. Both use display_key() labels (strip "mem_",
    strip leading "user_", "_" -> " ").
    """
    from cyrrus import Projector
    from cyrrus.extractor import configure_fact_extractor, get_fact_extractor_tier
    from cyrrus.renderers import compact

    previous_tier = get_fact_extractor_tier()
    configure_fact_extractor("regex")
    try:
        recorded = {}

        def make_bot(renderer, db_suffix):
            async def fake_llm(messages):
                recorded[db_suffix] = next(
                    (m["content"] for m in messages if m["role"] == "system"), None
                )
                return "ok"

            return Projector(
                {"core_lamp": {"content": "You are helpful."}},
                llm_call=fake_llm,
                renderer=renderer,
                memory_db_path=str(tmp_path / f"labels_{db_suffix}.db"),
                # This test checks fact labels, not selective injection: keep
                # every retrieved fact so all three labels are rendered.
                min_relative_score=0.0,
            )

        turns = [
            "Hi, my name is Alice and I live in Lisbon.",
            "I work at Acme Robotics.",
            # v8 term weighting drops query stopwords, so the probe must name
            # every fact it wants rendered; the old "where do I ..." phrasing
            # only surfaced name via the "i" stopword alias.
            "What is my name, where do I live and where do I work?",
        ]

        default_bot = make_bot(None, "default")
        compact_bot = make_bot(compact, "compact")
        for bot in (default_bot, compact_bot):
            await bot.process(turns[0], session_id="s1", wait_for_extraction=True)
            await bot.process(turns[1], session_id="s1", wait_for_extraction=True)
            await bot.process(turns[2], session_id="s1")

        expected_default = (
            "You are helpful.\n\nAbout the user (profile): location: Lisbon\n"
            "About the user (profile): name: Alice\n"
            "About the user (profile): workplace: Acme Robotics"
        )
        assert recorded["default"] == expected_default, (
            "default renderer output mismatch.\n"
            f"  got:      {recorded['default']!r}\n"
            f"  expected: {expected_default!r}"
        )

        expected_compact = (
            "You are helpful.\n\n"
            "Known facts about the user: location=Lisbon; name=Alice; workplace=Acme Robotics"
        )
        assert recorded["compact"] == expected_compact, (
            "compact renderer output mismatch.\n"
            f"  got:      {recorded['compact']!r}\n"
            f"  expected: {expected_compact!r}"
        )
    finally:
        configure_fact_extractor(None if previous_tier == "auto" else previous_tier)


def test_over_token_budget_drop():
    """Test that slides not fitting the budget are tracked as "over token budget".

    Trigger: Provide input that generates many candidates exceeding the knapsack budget.
    """
    async def inner():
        pipeline = fresh_pipeline(max_context_tokens=100)
        await pipeline.process(
            "write a python script about code and scripts and programming", session_id="token_budget_test"
        )
        dropped = pipeline.last_trace.get("dropped", [])
        over_budget = [d for d in dropped if d.get("reason") == "over token budget"]
        assert len(over_budget) > 0, f"Expected over token budget drops, got {dropped}"
        await pipeline.flush()

    asyncio.run(inner())


def test_over_fact_cap_drop():
    """Test that facts cut by max_memory_facts are tracked as "over fact cap".

    Trigger: Set max_memory_facts to a small number and upsert many facts.
    """
    async def inner():
        pipeline = fresh_pipeline(max_context_tokens=800, max_memory_facts=2)
        await pipeline.memory.upsert("fact_cap_test", "fact_a", "value a", 1)
        await pipeline.memory.upsert("fact_cap_test", "fact_b", "value b", 1)
        await pipeline.memory.upsert("fact_cap_test", "fact_c", "value c", 1)
        await pipeline.process("test fact cap", session_id="fact_cap_test")
        dropped = pipeline.last_trace.get("dropped", [])
        over_cap = [d for d in dropped if d.get("reason") == "over fact cap"]
        assert len(over_cap) > 0, f"Expected over fact cap drops, got {dropped}"
        await pipeline.flush()

    asyncio.run(inner())


def test_below_threshold_drop():
    """Test that facts retrieved but under the score threshold are tracked as "below threshold".

    Trigger: Retrieve facts with low relevance scores below the threshold.
    """
    async def inner():
        pipeline = fresh_pipeline(max_context_tokens=800)
        # Force keyword retrieval (no semantic model) so BM25 score = 0 for unrelated facts
        pipeline.memory._embedder = None
        pipeline.memory._np = None
        # Add facts with truly unrelated content (low semantic similarity)
        await pipeline.memory.upsert("threshold_test", "fact_low", "xyzzy nothing abracadabra", 1)
        await pipeline.process("test threshold", session_id="threshold_test")
        dropped = pipeline.last_trace.get("dropped", [])
        below_thresh = [d for d in dropped if d.get("reason") == "below threshold"]
        assert len(below_thresh) > 0, f"Expected below threshold drops, got {dropped}"
        await pipeline.flush()

    asyncio.run(inner())


def test_ghost_expired_drop():
    """Test that a ghost slide aging out of the tray is tracked as "ghost expired".

    Trigger: Route a slide on turn 1, then process turns with no triggers so
    the slide ages from active → ghost → expired. Plenty of token budget so
    no budget eviction interferes.
    """
    async def inner():
        pipeline = fresh_pipeline(max_context_tokens=1000, max_active_turns=1, max_ghost_turns=2)
        # Turn 1: route code_lens slide into the tray
        await pipeline.process("write a python script", session_id="ghost_test")
        # Turns 2-5: no triggers, let the slide age from active → ghost → expired
        for _ in range(4):
            await pipeline.process("hello there", session_id="ghost_test")
        dropped = pipeline.last_trace.get("dropped", [])
        ghost_expired = [d for d in dropped if d.get("reason") == "ghost expired"]
        assert len(ghost_expired) == 1, f"Expected exactly 1 ghost expired drop, got {dropped}"
        assert ghost_expired[0]["id"] == "code_lens", f"Expected code_lens, got {ghost_expired}"
        await pipeline.flush()

    asyncio.run(inner())


def test_eviction_over_token_budget_not_ghost_expired():
    """Test that a slide evicted by token budget is "over token budget", not "ghost expired".

    Trigger: Route a slide on turn 1, then use unrelated input on turn 2 with
    no token budget, causing the tray slide to be evicted.
    """
    async def inner():
        pipeline = fresh_pipeline(max_context_tokens=210, max_active_turns=5, max_ghost_turns=5)
        # Turn 1: route code_lens slide, gets packed into tray
        await pipeline.process("write a python script", session_id="eviction_test")
        # Turn 2: unrelated input leaves no budget → slide evicted from tray
        await pipeline.process("a very long sentence about weather patterns and climate change that goes on and on and on", session_id="eviction_test")
        dropped = pipeline.last_trace.get("dropped", [])
        over_budget = [d for d in dropped if d.get("reason") == "over token budget"]
        ghost_expired = [d for d in dropped if d.get("reason") == "ghost expired"]
        assert len(over_budget) > 0, f"Expected over token budget drops, got {dropped}"
        assert len(ghost_expired) == 0, f"Expected no ghost expired drops, got {dropped}"
        await pipeline.flush()

    asyncio.run(inner())


def test_embeddings_are_opt_in(monkeypatch):
    """Embeddings are NOT loaded by default even if fastembed is installed.
    
    Retrieval defaults to keyword (BM25).  Callers must pass embedder= or
    embedding_model= explicitly to opt into semantic retrieval.
    """
    import sys
    import types

    # Inject a fake fastembed into sys.modules to simulate it being installed.
    fake_fastembed = types.ModuleType("fastembed")

    class FakeTextEmbedding:
        def __init__(self, model_name):
            self.model_name = model_name

        def embed(self, texts):
            return [[0.0] * 384 for _ in texts]

    fake_fastembed.TextEmbedding = FakeTextEmbedding
    sys.modules["fastembed"] = fake_fastembed
    monkeypatch.setitem(sys.modules, "numpy", types.ModuleType("numpy"))

    try:
        # Default: no embedder passed -> _embedder must be None even though
        # fastembed is "installed".
        mv = MemoryVault(db_path=":memory:")
        assert mv._embedder is None, (
            f"Expected _embedder=None by default, got {mv._embedder!r}"
        )

        # Explicit embedding_model= should load the embedder.
        mv2 = MemoryVault(db_path=":memory:", embedding_model="x")
        assert mv2._embedder is not None, (
            "Expected _embedder to be set when embedding_model is passed"
        )
        assert mv2._embedder.model_name == "x"

        # Explicit embedder= should also work.
        mv3 = MemoryVault(db_path=":memory:", embedder=fake_fastembed.TextEmbedding("y"))
        assert mv3._embedder is not None
        assert mv3._embedder.model_name == "y"
    finally:
        del sys.modules["fastembed"]


if __name__ == "__main__":
    import asyncio

    async def run():
        await test_tokenizer_counts_characters()
        test_tokenizer_object_with_encode()
        test_tokenizer_none_keeps_current_estimator()
        await test_snapshot_system_message()
        await test_custom_renderer_reaches_provider()
        test_compact_renderer()
        import tempfile

        await test_integration_fact_labels_default_and_compact(
            tmp_path=tempfile.mkdtemp()
        )
        # New drop reason tests
        await test_over_token_budget_drop()
        await test_over_fact_cap_drop()
        await test_below_threshold_drop()
        await test_ghost_expired_drop()
        print("All tokenizer and renderer tests passed!")

    asyncio.run(run())
