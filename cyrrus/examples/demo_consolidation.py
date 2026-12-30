"""M3.4 demo: optional LLM consolidation — add/update/delete/noop decisions.

Consolidation is OFF by default. This demo enables it with a *scripted*
consolidator (a stand-in for the model) so the mechanics are visible:
when "I like pizza" is later contradicted by "I don't like pizza anymore",
the consolidator's DELETE decision retires the stale preference — keeping
its history — while the new dislike fact is stored.

With consolidation disabled (the default), the same turns rely on
heuristics only: supersession by key and spoken-correction retirement.
"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from cyrrus import Projector  # noqa: E402


class ScriptedConsolidator:
    """Plays the model's role with fixed decisions, so the demo is
    deterministic. A real deployment uses memory.consolidation="llm",
    which calls the configured chat model instead."""

    def __init__(self, rules):
        self.rules = rules  # {(new_key,): {"action":..., "target_key":...}}
        self.log = []

    async def decide(self, new_facts, candidates):
        out = []
        for key in new_facts:
            rule = self.rules.get(key, {"action": "add", "target_key": None})
            out.append(dict(rule, new_key=key, reason="scripted"))
            self.log.append((key, rule["action"], rule.get("target_key")))
        return out


async def main():
    async def llm(messages):
        return "ok"

    cons = ScriptedConsolidator({
        # "I don't like pizza anymore" extracts user_dislike; the consolidator
        # decides the old preference is now false -> DELETE (soft-retire).
        "user_dislike": {"action": "delete",
                         "target_key": "user_preference"},
    })

    bot = Projector.minimal(
        llm_call=llm,
        memory_db_path=os.path.join(tempfile.mkdtemp(), "demo.db"),
        consolidation=cons,
    )
    sid = "demo"

    print("=" * 70)
    print("consolidation ENABLED (scripted decisions stand in for the model)")
    print("=" * 70)
    await bot.process("I like pizza", session_id=sid, wait_for_extraction=True)
    print("\nturn 1 stored: user_preference = likes pizza")

    await bot.process("I don't like pizza anymore", session_id=sid,
                      wait_for_extraction=True)
    print("turn 2: consolidator decided:", cons.log[-1])

    rows = await bot.memory.export_facts(sid, include_superseded=True)
    print("\n--- fact store (history kept) ---")
    for row in rows:
        state = "RETIRED" if row.get("invalid_at") else "active "
        print("  [%s] %-18s = %s" % (state, row["key"], row["value"]))

    active = await bot.memory.export_facts(sid)
    print("\nactive keys:", sorted(r["key"] for r in active))
    print("\nNote: with consolidation OFF (the default) the same turns rely")
    print("on supersession + spoken-correction retirement heuristics only.")


asyncio.run(main())
