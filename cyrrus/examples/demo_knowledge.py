"""M4.1 demo: local document knowledge (RAG) end to end.

Ingest a folder of notes, ask a question through the projector, and watch
a document excerpt arrive in the system message — clearly marked as
untrusted data, with a citation in the trace.

Run:  python examples/demo_knowledge.py
"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cyrrus.knowledge import KnowledgeBase  # noqa: E402
from cyrrus.projector import Projector  # noqa: E402


async def main():
    workdir = tempfile.mkdtemp(prefix="cyrrus_kb_demo_")
    docs = os.path.join(workdir, "docs")
    os.makedirs(docs)
    with open(os.path.join(docs, "runbook.md"), "w", encoding="utf-8") as fh:
        fh.write(
            "# Deploy Runbook\n\n"
            "A rollback redeploys the previous artifact and typically "
            "completes in 5 minutes. Verify the health endpoint afterwards.\n\n"
            "The service exposes GET /healthz on the internal port.\n"
        )
    with open(os.path.join(docs, "handbook.txt"), "w", encoding="utf-8") as fh:
        fh.write(
            "The on-call rotation changes every two weeks. "
            "Escalate to the duty manager first.\n"
        )

    db = os.path.join(workdir, "memory.db")
    kb = KnowledgeBase(db_path=db)
    result = kb.ingest(docs)
    print("ingest: %d sources, %d chunks, %d skipped\n"
          % (result["sources"], result["chunks"], len(result["skipped"])))

    systems = []

    async def capture(messages):
        systems.append(messages[0]["content"])
        return "ok"

    bot = Projector(
        {"core_lamp": {"content": "You are a helpful assistant."}},
        llm_call=capture,
        memory_db_path=db,
        knowledge=kb,
        knowledge_max_tokens=500,
        knowledge_max_chunks=2,
    )
    await bot.process("how long does a rollback take?", session_id="demo")

    system = systems[-1]
    excerpt_at = system.find("Document excerpt")
    print("--- system message (knowledge part) ---")
    print(system[excerpt_at:excerpt_at + 400] if excerpt_at >= 0 else "(none)")
    print("\n--- trace citations ---")
    for c in bot.last_trace().get("knowledge_citations", []):
        print("  %s part %d  score %.2f" % (
            os.path.basename(c["source"]), c["chunk_index"] + 1, c["score"]))

    # Re-ingest: unchanged files are skipped.
    again = kb.ingest(docs)
    print("\nre-ingest unchanged: sources=%d unchanged=%d"
          % (again["sources"], len(again["unchanged"])))

    kb.close()


if __name__ == "__main__":
    asyncio.run(main())
