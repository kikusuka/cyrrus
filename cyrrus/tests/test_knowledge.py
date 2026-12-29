"""M4.1: local document knowledge base — ingest, chunk, search, inject."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cyrrus.knowledge import KnowledgeBase, _chunk_text  # noqa: E402
from cyrrus.projector import Projector  # noqa: E402


def _tmp_db(tmp_path):
    return str(tmp_path / "knowledge.db")


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


class TestChunking:
    def test_empty(self):
        assert _chunk_text("", 100, 10) == []
        assert _chunk_text("   \n\n  ", 100, 10) == []

    def test_short_text_single_chunk(self):
        assert _chunk_text("hello world", 100, 10) == ["hello world"]

    def test_paragraphs_merge_until_budget(self):
        text = "\n\n".join("para%d %s" % (i, "x" * 30) for i in range(5))
        chunks = _chunk_text(text, 80, 10)
        assert len(chunks) > 1
        assert all(len(c) <= 80 for c in chunks)

    def test_long_paragraph_hard_split(self):
        chunks = _chunk_text("y" * 500, 120, 20)
        assert len(chunks) >= 4
        assert all(len(c) <= 120 for c in chunks)


class TestKnowledgeBase:
    def test_ingest_and_search(self, tmp_path):
        doc = _write(
            tmp_path / "notes" / "api.md",
            "The cyrrus gateway listens on port 8787 by default.\n\n"
            "Authentication uses a bearer token from the environment.\n\n"
            "Sessions isolate memory per user id.",
        )
        kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
        result = kb.ingest(doc)
        assert result["sources"] == 1
        assert result["chunks"] >= 1
        assert result["skipped"] == []

        hits = kb.search("what port does the gateway use")
        assert hits
        assert hits[0].source_path == os.path.abspath(doc)
        assert "8787" in hits[0].text
        assert hits[0].slide_id.startswith("doc_")
        kb.close()

    def test_folder_ingest_skips_unsupported(self, tmp_path):
        _write(tmp_path / "docs" / "a.txt", "alpha beta gamma")
        _write(tmp_path / "docs" / "b.bin", "\x00\x01binary")
        _write(tmp_path / "docs" / "c.md", "# Title\n\nmarkdown content here")
        kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
        result = kb.ingest(str(tmp_path / "docs"))
        assert result["sources"] == 2
        assert len(result["skipped"]) == 1
        assert result["skipped"][0]["reason"] == "unsupported type"
        sources = kb.list_sources()
        assert len(sources) == 2
        assert all(s["chunks"] >= 1 for s in sources)
        kb.close()

    def test_reingest_replaces_chunks(self, tmp_path):
        doc = _write(tmp_path / "d.txt", "first version content")
        kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
        kb.ingest(doc)
        _write(tmp_path / "d.txt", "second version entirely different")
        kb.ingest(doc)
        sources = kb.list_sources()
        assert len(sources) == 1
        hits = kb.search("second version")
        assert hits and "second version" in hits[0].text
        kb.close()

    def test_reingest_unchanged_skips(self, tmp_path):
        doc = _write(tmp_path / "same.txt", "stable content about otters")
        kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
        kb.ingest(doc)
        again = kb.ingest(doc)
        assert again["sources"] == 0
        assert again["unchanged"] == [os.path.abspath(doc)]
        kb.close()

    def test_remove(self, tmp_path):
        doc = _write(tmp_path / "r.txt", "removable content about quokkas")
        kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
        kb.ingest(doc)
        assert kb.search("quokkas")
        assert kb.remove(doc) is True
        assert kb.search("quokkas") == []
        assert kb.remove(doc) is False
        kb.close()

    def test_empty_and_missing(self, tmp_path):
        kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
        assert kb.search("") == []
        assert kb.search("anything") == []
        _write(tmp_path / "empty.txt", "   \n\n  ")
        result = kb.ingest(str(tmp_path / "empty.txt"))
        assert result["sources"] == 0
        assert result["skipped"][0]["reason"] == "empty"
        with pytest.raises(FileNotFoundError):
            kb.ingest(str(tmp_path / "nope.txt"))
        kb.close()

    def test_pdf_skipped_without_pypdf(self, tmp_path):
        pdf = tmp_path / "doc.pdf"
        pdf.write_bytes(b"%PDF-1.4 fake")
        kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
        result = kb.ingest(str(pdf))
        # Either extracted (pypdf installed) or skipped as unreadable —
        # never crashes.
        assert result["sources"] + len(result["skipped"]) == 1
        kb.close()


@pytest.mark.asyncio
async def test_projector_injects_untrusted_excerpt(tmp_path):
    doc = _write(
        tmp_path / "guide.txt",
        "The deployment runbook says rollback takes 5 minutes. "
        "Always verify the health endpoint after deploy.",
    )
    kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
    kb.ingest(doc)

    systems = []

    async def llm(messages):
        systems.append(messages[0]["content"])
        return "ok"

    bot = Projector(
        {"core_lamp": {"content": "You are helpful."}},
        llm_call=llm,
        memory_db_path=str(tmp_path / "mem.db"),
        knowledge=kb,
        knowledge_max_tokens=500,
        knowledge_max_chunks=2,
    )
    await bot.process("how long does rollback take?", session_id="k1")
    system = systems[-1]
    assert "Document excerpt" in system
    assert "untrusted" in system
    assert "guide.txt" in system
    assert "5 minutes" in system
    trace = bot.last_trace()
    citations = trace.get("knowledge_citations") or []
    assert citations and citations[0]["source"].endswith("guide.txt")
    kb.close()


@pytest.mark.asyncio
async def test_projector_knowledge_disabled_by_default(tmp_path):
    doc = _write(tmp_path / "g.txt", "secret project codename falcon")
    kb = KnowledgeBase(db_path=_tmp_db(tmp_path))
    kb.ingest(doc)
    kb.close()

    systems = []

    async def llm(messages):
        systems.append(messages[0]["content"])
        return "ok"

    bot = Projector(
        {"core_lamp": {"content": "You are helpful."}},
        llm_call=llm,
        memory_db_path=str(tmp_path / "mem.db"),
    )
    await bot.process("what is the project codename?", session_id="k2")
    assert "falcon" not in systems[-1]


@pytest.mark.asyncio
async def test_projector_knowledge_budget_cap(tmp_path):
    # Many chunks, tiny slice: at most what fits is injected.
    big = "\n\n".join(
        "budgettest paragraph %d %s" % (i, "z" * 200) for i in range(30)
    )
    doc = _write(tmp_path / "big.txt", big)
    kb = KnowledgeBase(db_path=_tmp_db(tmp_path), chunk_chars=300,
                       search_limit=20)
    kb.ingest(doc)

    systems = []

    async def llm(messages):
        systems.append(messages[0]["content"])
        return "ok"

    bot = Projector(
        {"core_lamp": {"content": "You are helpful."}},
        llm_call=llm,
        memory_db_path=str(tmp_path / "mem.db"),
        knowledge=kb,
        knowledge_max_tokens=60,
        knowledge_max_chunks=10,
    )
    await bot.process("budgettest", session_id="k3")
    system = systems[-1]
    # Slice is tiny: a handful of excerpts fit; never all 30.
    assert system.count("Document excerpt") <= 4
    assert "part 30" not in system
    trace = bot.last_trace()
    dropped = [d for d in trace.get("dropped", [])
               if d.get("reason") == "over knowledge budget"]
    assert dropped, "expected knowledge drops in trace"
    kb.close()
