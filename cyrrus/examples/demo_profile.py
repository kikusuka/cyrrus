"""M3.3 demo: generic questions now get the profile, episodic facts do not leak.

Teaches the bot a few facts, asks an unrelated generic question, and prints
the system context plus the trace reasons the dashboard would show.
"""
import asyncio
import sys
import tempfile
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cyrrus import Projector  # noqa: E402


async def main():
    systems = []

    async def llm(messages):
        systems.append(messages[0]["content"])
        return "Here's what I know about you."

    bot = Projector.minimal(
        llm_call=llm,
        memory_db_path=os.path.join(tempfile.mkdtemp(), "demo.db"),
    )

    # The user teaches facts over two turns (as a real app would extract them).
    await bot.process("my name is Ada Lovelace", session_id="demo", wait_for_extraction=True)
    await bot.process("I moved to Porto last month", session_id="demo", wait_for_extraction=True)
    await bot.process("I prefer dark mode in every app", session_id="demo", wait_for_extraction=True)
    await bot.memory.upsert("demo", "user_trip", "plan a trip to Rome in May", 7)

    print("=" * 70)
    print("Q: tell me about myself")
    print("=" * 70)
    reply = await bot.process("tell me about myself", session_id="demo")
    print("\n--- system message ---")
    print(systems[-1])
    print("\n--- model reply ---")
    print(reply)
    print("\n--- trace candidates (what the dashboard shows) ---")
    for c in bot.last_trace["candidates"]:
        if c.get("source") == "fact":
            print("  %-16s score=%-5s included=%-5s reason=%s" % (
                c.get("key"), c.get("score"), c.get("included"),
                c.get("reason") or c.get("dropped_reason")))

    print("\n" + "=" * 70)
    print("Q: what is the capital of France?")
    print("=" * 70)
    await bot.process("what is the capital of France?", session_id="demo")
    print("\n--- system message (memory section) ---")
    for line in systems[-1].splitlines():
        if "user" in line.lower() or "profile" in line.lower() or "Fact" in line:
            print(" ", line)
    print("\n(episodic fact 'plan a trip to Rome in May' correctly absent:",
          "Rome" not in systems[-1], ")")


asyncio.run(main())
