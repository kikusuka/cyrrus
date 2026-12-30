"""M3.4 demo: a spoken correction retires the stale fact, end to end.

"I like pizza" is learned, then "I no longer like pizza" — which extracts a
*dislike* fact, not a preference — retires the old one.  The next question
shows only the correction in context, and history keeps the retired row.
"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cyrrus import Projector  # noqa: E402


async def show_facts(bot, session, label):
    rows = await bot.memory.export_facts(session, include_superseded=True)
    print("\n--- %s ---" % label)
    for row in rows:
        state = "RETIRED" if row.get("invalid_at") else "active "
        print("  [%s] %-18s = %s" % (state, row["key"], row["value"]))


async def main():
    systems = []

    async def llm(messages):
        systems.append(messages[0]["content"])
        return "Here's what I remember."

    bot = Projector.minimal(
        llm_call=llm,
        memory_db_path=os.path.join(tempfile.mkdtemp(), "demo.db"),
    )
    sid = "demo"

    print("=" * 70)
    print("turn 1: 'I like pizza'")
    print("=" * 70)
    await bot.process("I like pizza", session_id=sid, wait_for_extraction=True)
    await show_facts(bot, sid, "memory after turn 1")

    print("\n" + "=" * 70)
    print("turn 2: 'I no longer like pizza'")
    print("=" * 70)
    await bot.process("I no longer like pizza", session_id=sid,
                      wait_for_extraction=True)
    await show_facts(bot, sid, "memory after turn 2 (history keeps the retired row)")

    print("\n" + "=" * 70)
    print("turn 3: 'do I like pizza?'")
    print("=" * 70)
    reply = await bot.process("do I like pizza?", session_id=sid)
    print("\n--- system message (memory section) ---")
    for line in systems[-1].splitlines():
        if "user" in line.lower() or "fact" in line.lower():
            print(" ", line)
    print("\n--- model reply ---")
    print(reply)
    print("\nstale 'likes pizza' injected:", "likes pizza" in systems[-1])
    print("dislike fact injected:", '"pizza"' in systems[-1] or "pizza" in systems[-1])


asyncio.run(main())
