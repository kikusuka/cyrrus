"""M3.5 demo: topic expiry — facts idle past fact_ttl_days stop injecting.

Four facts are stored directly (extraction is not what this demo shows),
then the travel facts are aged 40 days — beyond the 30-day TTL — the way
real elapsed time would.  A query that shares MORE tokens with the stale
travel fact than with the fresh dinner fact still only injects the dinner
fact, and the trace says why: "expired".  Expired rows are never deleted;
they stay in the store and in History.
"""
import asyncio
import os
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cyrrus import Projector  # noqa: E402

DB = os.path.join(tempfile.mkdtemp(), "demo.db")
SID = "demo"


def age_facts(keywords, days):
    conn = sqlite3.connect(DB)
    try:
        placeholders = ",".join("?" * len(keywords))
        conn.execute(
            "UPDATE facts SET last_accessed=? WHERE session_id=? "
            "AND keyword IN (%s)" % placeholders,
            (time.time() - days * 86400.0, SID, *keywords),
        )
        conn.commit()
    finally:
        conn.close()


async def main():
    systems = []

    async def llm(messages):
        systems.append(messages[0]["content"])
        return "Here's what I remember."

    bot = Projector.minimal(llm_call=llm, memory_db_path=DB)

    print("=" * 70)
    print("topic A: travel planning")
    print("=" * 70)
    for kw, val in [
        ("user_trip", "plan a trip to Rome in May"),
        ("user_hotel", "book a hotel near the Colosseum"),
    ]:
        await bot.memory.upsert(SID, kw, val, len(val.split()))
        print("  stored: %s = %s" % (kw, val))

    print("\n(simulating 40 days passing with no travel questions...)")
    age_facts(["user_trip", "user_hotel"], 40)

    print("\n" + "=" * 70)
    print("topic B: dinner planning")
    print("=" * 70)
    for kw, val in [
        ("user_dinner", "plan a dinner party on Saturday"),
        ("user_recipe", "cook a lasagna for the party"),
    ]:
        await bot.memory.upsert(SID, kw, val, len(val.split()))
        print("  stored: %s = %s" % (kw, val))

    print("\n" + "=" * 70)
    print("query: 'plan the Rome trip dinner'")
    print("  (lexically the STALE travel fact is the better match)")
    print("=" * 70)
    await bot.process("plan the Rome trip dinner", session_id=SID)

    system_msg = systems[-1]
    print("\n--- system message (memory section) ---")
    for line in system_msg.splitlines():
        if "About the user" in line or "Fact:" in line:
            print(" ", line.strip())

    print("\n--- trace: what happened to each fact ---")
    candidates = bot.memory.last_retrieval_trace.to_dict()["candidates"]
    for c in candidates:
        if c.get("source") == "fact":
            state = "INCLUDED" if c.get("included") else "dropped"
            reason = c.get("reason") or c.get("dropped_reason") or ""
            print("  %-14s %-8s %s" % (c.get("id"), state, reason))

    print("\nstale 'trip to Rome' injected:", "Rome" in system_msg)
    rows = await bot.memory.export_facts(SID, include_superseded=True)
    stored = [r.get("key") for r in rows]
    print("expired facts still stored:",
          all(k in stored for k in ("user_trip", "user_hotel")))


asyncio.run(main())
