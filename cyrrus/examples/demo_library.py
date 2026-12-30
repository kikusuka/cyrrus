"""M4.2 demo: cyrrus as a context-management library for your own harness.

No gateway, no proxy — just ``remember`` / ``recall`` / ``context_for``
against a local SQLite store, plus deterministic history compaction.

Run:  python examples/demo_library.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cyrrus import Cyrrus, compact_messages  # noqa: E402


def main():
    fd, db = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.unlink(db)

    mem = Cyrrus(db_path=db)
    print("cyrrus library API v%s\n" % mem.api_version)

    # -- the harness learns facts about its user ------------------------- #
    mem.remember("user_name", "Ada Lovelace")
    mem.remember("user_location", "Porto")
    mem.remember("user_preference", "dark mode and concise answers")
    print("remembered 3 facts (session=%r)" % "default")

    # -- a turn arrives: assemble context ------------------------------- #
    messages = [
        {"role": "user", "content": "quick question — what's my name again?"}
    ]
    ctx = mem.context_for(messages)
    print("\ncontext_for ->")
    print("  text:   %r" % ctx["text"].splitlines()[0])
    print("  facts:  %s" % [f["key"] for f in ctx["facts"]])
    print("  tokens: %d" % ctx["tokens"])

    # -- recall for non-prompt uses (RAG-ish lookups, tools) ------------- #
    hits = mem.recall("where do I live")
    print("\nrecall('where do I live') -> %s" % [h["key"] for h in hits])

    # -- compaction: keep the prompt lean ------------------------------- #
    history = [{"role": "user" if i % 2 == 0 else "assistant",
                "content": "turn %d" % i} for i in range(10)]
    compact = compact_messages(history, keep_recent=4)
    print("\ncompact_messages(10 turns, keep_recent=4) -> %d messages"
          % len(compact))
    print("  first: %r" % compact[0]["content"])

    # -- control: forget ------------------------------------------------ #
    print("\nforget('user_location') ->", mem.forget("user_location"))
    print("recall('where') ->", mem.recall("where do I live"))

    mem.close()
    for suffix in ("", "-wal", "-shm"):
        try:
            os.unlink(db + suffix)
        except OSError:
            pass


if __name__ == "__main__":
    main()
