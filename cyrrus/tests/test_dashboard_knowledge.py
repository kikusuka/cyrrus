"""M4.1: dashboard endpoints for the document knowledge base."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from cyrrus.config import validate_config  # noqa: E402
from cyrrus.knowledge import KnowledgeBase  # noqa: E402
from cyrrus.projector import Projector  # noqa: E402
from dashboard_helpers import DashboardHarness  # noqa: E402


async def _llm(messages):
    return "unused"


def _config(tmp_path):
    return validate_config({
        "provider": {"service": "ollama",
                     "base_url": "http://127.0.0.1:9/v1",
                     "model": "test-model"},
        "memory": {"db_path": str(tmp_path / "kb.sqlite")},
    })


def _projector(tmp_path, with_knowledge=True):
    kwargs = {}
    if with_knowledge:
        kwargs["knowledge"] = KnowledgeBase(
            db_path=str(tmp_path / "kb.sqlite"), search_limit=10
        )
    return Projector(
        {"core_lamp": {"content": "Be concise."}},
        _llm,
        memory_db_path=str(tmp_path / "kb.sqlite"),
        **kwargs,
    )


def _ui(harness):
    return {"X-Cyrrus-UI": harness.gateway.ui_token}


def _doc(tmp_path):
    path = tmp_path / "handbook.txt"
    path.write_text(
        "The on-call rotation changes every two weeks. "
        "Escalation goes to the duty manager first.",
        encoding="utf-8",
    )
    return str(path)


def test_knowledge_endpoints_roundtrip(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        doc = _doc(tmp_path)

        empty = harness.call("GET", "/cyrrus/api/v1/knowledge/sources")
        assert empty.status == 200
        assert empty.json()["sources"] == []

        ingest = harness.call(
            "POST", "/cyrrus/api/v1/knowledge/sources",
            body={"path": doc}, headers=_ui(harness),
        )
        assert ingest.status == 200, ingest.body[:300]
        body = ingest.json()
        assert body["ok"] is True and body["sources"] == 1
        assert body["chunks"] >= 1

        sources = harness.call("GET", "/cyrrus/api/v1/knowledge/sources")
        assert len(sources.json()["sources"]) == 1
        assert sources.json()["sources"][0]["path"] == os.path.abspath(doc)

        search = harness.call(
            "GET", "/cyrrus/api/v1/knowledge/search?q=escalation%20manager"
        )
        assert search.status == 200
        hits = search.json()["hits"]
        assert hits and hits[0]["source_name"] == "handbook.txt"
        assert "escalation" in hits[0]["excerpt"].lower()

        remove = harness.call(
            "DELETE", "/cyrrus/api/v1/knowledge/sources",
            body={"path": doc}, headers=_ui(harness),
        )
        assert remove.status == 200
        assert remove.json()["removed"] is True
        assert harness.call(
            "GET", "/cyrrus/api/v1/knowledge/sources"
        ).json()["sources"] == []
    finally:
        harness.close()


def test_knowledge_ingest_validation(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        bad = harness.call(
            "POST", "/cyrrus/api/v1/knowledge/sources",
            body={"path": ""}, headers=_ui(harness),
        )
        assert bad.status == 400
        missing = harness.call(
            "POST", "/cyrrus/api/v1/knowledge/sources",
            body={"path": str(tmp_path / "nope.txt")}, headers=_ui(harness),
        )
        assert missing.status == 404
        no_query = harness.call("GET", "/cyrrus/api/v1/knowledge/search")
        assert no_query.status == 400
    finally:
        harness.close()


def test_knowledge_disabled_404(tmp_path):
    harness = DashboardHarness(
        _config(tmp_path), _projector(tmp_path, with_knowledge=False)
    )
    try:
        response = harness.call("GET", "/cyrrus/api/v1/knowledge/sources")
        assert response.status == 404
        assert response.json()["error"]["code"] == "knowledge_disabled"
    finally:
        harness.close()
