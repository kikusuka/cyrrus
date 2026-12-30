"""M4.2: stable library API — Cyrrus / AsyncCyrrus / compact_messages."""
import asyncio
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cyrrus.library import (  # noqa: E402
    LIBRARY_API_VERSION,
    AsyncCyrrus,
    Cyrrus,
    compact_messages,
)


def _tmp_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.unlink(path)
    return path


class TestCompactMessages(unittest.TestCase):
    def test_keeps_recent_verbatim(self):
        msgs = [{"role": "user", "content": f"m{i}"} for i in range(6)]
        out = compact_messages(msgs, keep_recent=2)
        self.assertEqual(len(out), 3)  # placeholder + 2 recent
        self.assertIn("4 earlier", out[0]["content"])
        self.assertEqual(out[1]["content"], "m4")
        self.assertEqual(out[2]["content"], "m5")

    def test_short_history_untouched(self):
        msgs = [{"role": "user", "content": "hi"}]
        self.assertEqual(compact_messages(msgs), msgs)

    def test_max_tokens_drops_oldest(self):
        msgs = [{"role": "user", "content": " ".join(["w"] * 50)} for _ in range(4)]
        out = compact_messages(msgs, keep_recent=4, max_tokens=60)
        self.assertLessEqual(sum(len(m["content"].split()) for m in out), 60 + 8)
        self.assertTrue(all(m["role"] == "user" for m in out))

    def test_empty(self):
        self.assertEqual(compact_messages([]), [])
        self.assertEqual(compact_messages(None), [])


class TestSyncCyrrus(unittest.TestCase):
    def setUp(self):
        self.db = _tmp_db()
        self.mem = Cyrrus(db_path=self.db)

    def tearDown(self):
        self.mem.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.db + suffix)
            except OSError:
                pass

    def test_remember_recall_roundtrip(self):
        self.mem.remember("user_name", "Ada Lovelace")
        self.mem.remember("user_location", "Porto")
        hits = self.mem.recall("what is my name")
        keys = [h["key"] for h in hits]
        self.assertIn("user_name", keys)
        self.assertEqual(hits[keys.index("user_name")]["value"], "Ada Lovelace")

    def test_context_for_injects_and_traces(self):
        self.mem.remember("user_name", "Ada Lovelace")
        ctx = self.mem.context_for(
            [{"role": "user", "content": "do you know my name?"}]
        )
        self.assertIn("Ada Lovelace", ctx["text"])
        self.assertEqual(ctx["facts"][0]["key"], "user_name")
        self.assertGreater(ctx["tokens"], 0)
        self.assertIsNotNone(ctx["trace"])

    def test_context_for_empty_when_no_match(self):
        ctx = self.mem.context_for([{"role": "user", "content": "hello"}])
        self.assertEqual(ctx["text"], "")
        self.assertEqual(ctx["facts"], [])
        self.assertEqual(ctx["tokens"], 0)

    def test_context_for_no_user_message(self):
        ctx = self.mem.context_for([{"role": "assistant", "content": "hi"}])
        self.assertEqual(ctx["facts"], [])

    def test_forget(self):
        self.mem.remember("user_name", "Ada")
        self.assertTrue(self.mem.forget("user_name"))
        self.assertFalse(self.mem.forget("user_name"))
        self.assertEqual(self.mem.recall("name"), [])

    def test_history_and_sessions(self):
        self.mem.remember("user_city", "Lisbon")
        self.mem.remember("user_city", "Porto")
        hist = self.mem.history("user_city")
        self.assertEqual(len(hist), 2)
        sessions = self.mem.sessions()
        self.assertTrue(any(s.get("session_id") == "default" or
                            s.get("id") == "default" for s in sessions))

    def test_session_isolation(self):
        self.mem.remember("user_name", "Ada", session="app_a")
        self.assertEqual(self.mem.recall("name", session="app_b"), [])
        self.assertTrue(self.mem.recall("name", session="app_a"))

    def test_api_version(self):
        self.assertEqual(self.mem.api_version, LIBRARY_API_VERSION)

    def test_context_manager(self):
        with Cyrrus(db_path=self.db) as m:
            m.remember("k", "v")
            self.assertTrue(m.recall("k"))


class TestAsyncCyrrus(unittest.TestCase):
    def setUp(self):
        self.db = _tmp_db()

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.db + suffix)
            except OSError:
                pass

    def test_async_roundtrip(self):
        async def run():
            mem = AsyncCyrrus(db_path=self.db)
            await mem.remember("user_name", "Grace Hopper")
            hits = await mem.recall("compiler pioneer")
            ctx = await mem.context_for(
                [{"role": "user", "content": "who am I?"}]
            )
            facts = await mem.facts()
            await mem.aclose()
            return hits, ctx, facts

        hits, ctx, facts = asyncio.run(run())
        self.assertTrue(any("user_name" == h["key"] for h in hits))
        self.assertIn("Grace Hopper", ctx["text"])
        self.assertEqual(len(facts), 1)

    def test_async_forget(self):
        async def run():
            mem = AsyncCyrrus(db_path=self.db)
            await mem.remember("k", "v")
            gone = await mem.forget("k")
            await mem.aclose()
            return gone

        self.assertTrue(asyncio.run(run()))


if __name__ == "__main__":
    unittest.main()
