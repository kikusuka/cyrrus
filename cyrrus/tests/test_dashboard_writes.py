import asyncio
import json
import os

import pytest

from cyrrus import dashboard_api
from cyrrus.config import validate_config
from cyrrus.projector import Projector
from dashboard_helpers import DashboardHarness


async def _llm(messages):
    return "unused"


def _config(tmp_path, provider=None, api_key_env=None):
    settings = {
        "provider": provider or {"service": "ollama", "base_url": "http://127.0.0.1:9/v1",
                                 "model": "test-model"},
        "memory": {"db_path": str(tmp_path / "writes.sqlite")},
    }
    if api_key_env:
        settings["gateway"] = {"api_key_env": api_key_env}
    return validate_config(settings)


def _projector(tmp_path):
    return Projector(
        {"core_lamp": {"content": "Be concise."}},
        _llm,
        memory_db_path=str(tmp_path / "writes.sqlite"),
    )


def _ui(harness):
    return {"X-Cyrrus-UI": harness.gateway.ui_token}


def _seed(harness):
    async def run():
        await harness.gateway.projector.memory.upsert("work", "user_location", "Lisbon", 2)
        await harness.gateway.projector.memory.upsert("work", "friend_city", "Berlin", 2)

    asyncio.run(run())


def _error(response, status, code):
    assert response.status == status, (status, response.status, response.body[:300])
    body = response.json()
    assert set(body) == {"error"}, body
    assert set(body["error"]) == {"code", "message"}, body
    assert body["error"]["code"] == code, body


def test_post_fact_creates_and_supersedes(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        _seed(harness)
        response = harness.call("POST", "/cyrrus/api/v1/sessions/work/facts",
                                body={"key": "user_location", "value": "Porto"},
                                headers=_ui(harness))
        assert response.status == 201, (response.status, response.body[:300])
        item = response.json()
        assert set(item) == {"key", "value", "updated_at", "valid_at", "invalid_at"}, item
        assert item["key"] == "user_location"
        assert item["value"] == "Porto"
        assert item["invalid_at"] is None

        listed = harness.call("GET", "/cyrrus/api/v1/sessions/work/facts").json()
        assert listed["total"] == 2
        assert [row["value"] for row in listed["items"] if row["key"] == "user_location"] == ["Porto"]

        superseded = harness.call(
            "GET", "/cyrrus/api/v1/sessions/work/facts?include_superseded=1"
        ).json()
        assert superseded["total"] == 3
        old = [row for row in superseded["items"] if row["value"] == "Lisbon"]
        assert old and old[0]["invalid_at"]

        history = harness.call(
            "GET", "/cyrrus/api/v1/sessions/work/history?key=user_location"
        ).json()
        assert [row["value"] for row in history["versions"]] == ["Lisbon", "Porto"]
    finally:
        harness.close()


@pytest.mark.parametrize("body,code", [
    ({"value": "no key"}, "invalid_body"),
    ({"key": "user_pet", "value": 17}, "invalid_value"),
    ({"key": "", "value": "x"}, "invalid_key"),
    ({"key": "x" * 300, "value": "x"}, "invalid_key"),
    ({"key": "ok", "value": "x" * 3000}, "invalid_value"),
    (["not", "an", "object"], "invalid_body"),
])
def test_post_fact_validation(tmp_path, body, code):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        response = harness.call("POST", "/cyrrus/api/v1/sessions/work/facts",
                                body=body, headers=_ui(harness))
        _error(response, 400, code)
    finally:
        harness.close()


def test_post_fact_rejects_invalid_session(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        response = harness.call("POST", "/cyrrus/api/v1/sessions/%20/facts",
                                body={"key": "k", "value": "v"}, headers=_ui(harness))
        _error(response, 400, "invalid_session")
    finally:
        harness.close()


def test_delete_fact_and_session(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        _seed(harness)
        deleted = harness.call("DELETE", "/cyrrus/api/v1/sessions/work/facts/friend_city",
                               headers=_ui(harness))
        assert deleted.status == 204, (deleted.status, deleted.body[:200])
        assert deleted.body == b""
        assert harness.call("GET", "/cyrrus/api/v1/sessions/work/facts").json()["total"] == 1

        again = harness.call("DELETE", "/cyrrus/api/v1/sessions/work/facts/friend_city",
                             headers=_ui(harness))
        assert again.status == 204

        removed = harness.call("DELETE", "/cyrrus/api/v1/sessions/work",
                               headers=_ui(harness))
        assert removed.status == 204, (removed.status, removed.body[:200])
        assert removed.body == b""
        sessions = harness.call("GET", "/cyrrus/api/v1/sessions").json()["items"]
        assert all(item["id"] != "work" for item in sessions)
    finally:
        harness.close()


@pytest.mark.parametrize("path", [
    "/cyrrus/api/v1/sessions/%20",
    "/cyrrus/api/v1/sessions/work/facts/%20",
])
def test_delete_rejects_invalid_identifiers(tmp_path, path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        response = harness.call("DELETE", path, headers=_ui(harness))
        assert response.status in (400, 404), (response.status, response.body[:200])
        if response.status == 400:
            assert response.json()["error"]["code"] in ("invalid_session", "invalid_key")
    finally:
        harness.close()


def test_export_downloads_cli_format(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        _seed(harness)
        response = harness.call("GET", "/cyrrus/api/v1/sessions/work/export")
        assert response.status == 200, (response.status, response.body[:300])
        assert response.header("content-type").startswith("application/json")
        disposition = response.header("content-disposition") or ""
        assert disposition.startswith("attachment")
        assert "work" in disposition
        rows = response.json()
        assert isinstance(rows, list)
        expected = asyncio.run(harness.gateway.projector.memory.export_facts("work"))
        assert rows == expected
    finally:
        harness.close()


def test_settings_put_applies_subset_and_writes_secret_only_to_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    provider = {"service": "openai", "base_url": "https://api.openai.com/v1",
                "model": "gpt-4o-mini", "api_key_env": "OPENAI_API_KEY"}
    harness = DashboardHarness(_config(tmp_path, provider), _projector(tmp_path))
    try:
        response = harness.call("PUT", "/cyrrus/api/v1/settings", body={
            "memory": {"trace_values": True, "retrieval": "bm25", "min_relative_score": 0.7},
            "provider": {"model": "gpt-4.1", "api_key": "sk-dashboard-secret"},
            "gateway": {"mode": "manage", "session": "desk"},
        }, headers=_ui(harness))
        assert response.status == 200, (response.status, response.body[:300])
        assert response.json() == {"saved": True, "restart_required": False}

        settings = harness.call("GET", "/cyrrus/api/v1/settings").json()
        assert settings["memory"]["trace_values"] is True
        assert settings["memory"]["retrieval"] == "bm25"
        assert settings["memory"]["min_relative_score"] == 0.7
        assert settings["provider"]["model"] == "gpt-4.1"
        assert settings["provider"]["api_key"] == {"set": True}
        assert settings["gateway"] == {"mode": "manage", "session": "desk"}
        assert harness.gateway.projector.memory.trace_values is True
        assert harness.gateway.projector.memory.min_relative_score == 0.7

        config_text = (tmp_path / "cyrrus.config.json").read_text(encoding="utf-8")
        assert "sk-dashboard-secret" not in config_text
        assert json.loads(config_text)["memory"]["retrieval"] == "keyword"
        env_text = (tmp_path / ".env").read_text(encoding="utf-8")
        assert "OPENAI_API_KEY=sk-dashboard-secret" in env_text
        assert ".env" in (tmp_path / ".gitignore").read_text(encoding="utf-8")
    finally:
        harness.close()


@pytest.mark.parametrize("body", [
    {"memory": {"retrieval": "magic"}},
    {"memory": {"min_relative_score": 2}},
    {"gateway": {"mode": "bad"}},
    {"memory": {"unknown": 1}},
    {"provider": {"api_key": {"set": True}}},
])
def test_settings_put_invalid_values_are_422(tmp_path, monkeypatch, body):
    monkeypatch.chdir(tmp_path)
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        response = harness.call("PUT", "/cyrrus/api/v1/settings", body=body,
                                headers=_ui(harness))
        _error(response, 422, "invalid_settings")
        assert not (tmp_path / "cyrrus.config.json").exists()
    finally:
        harness.close()


def test_setup_status(tmp_path, monkeypatch):
    detected = [{"service": "ollama", "base_url": "http://127.0.0.1:11434/v1",
                 "models": ["llama3.1"]}]
    monkeypatch.setattr(dashboard_api, "_setup_probe", lambda: detected)
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        response = harness.call("GET", "/cyrrus/api/v1/setup/status")
        assert response.status == 200, (response.status, response.body[:300])
        body = response.json()
        assert set(body) == {"onboarded", "detected", "provider"}
        assert body["onboarded"] is False
        assert body["detected"] == detected
        assert body["provider"] == {"configured": True}
    finally:
        harness.close()


def test_setup_post_saves_provider_and_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    detected = []
    monkeypatch.setattr(dashboard_api, "_setup_probe", lambda: detected)
    harness = DashboardHarness(_config(tmp_path, {"service": None}), _projector(tmp_path))
    try:
        response = harness.call("POST", "/cyrrus/api/v1/setup", body={
            "service": "openai",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4o-mini",
            "api_key": "sk-setup-secret",
        }, headers=_ui(harness))
        assert response.status == 200, (response.status, response.body[:300])
        assert response.json() == {
            "saved": True,
            "gateway_url": "http://127.0.0.1:%d/v1" % harness.port,
        }
        saved = json.loads((tmp_path / "cyrrus.config.json").read_text(encoding="utf-8"))
        assert saved["ui"]["onboarded"] is True
        assert saved["provider"]["service"] == "openai"
        assert saved["provider"]["model"] == "gpt-4o-mini"
        assert saved["provider"]["api_key_env"] == "OPENAI_API_KEY"
        assert "sk-setup-secret" not in json.dumps(saved)
        assert "OPENAI_API_KEY=sk-setup-secret" in (tmp_path / ".env").read_text(encoding="utf-8")

        settings = harness.call("GET", "/cyrrus/api/v1/settings").json()
        assert settings["provider"]["api_key"] == {"set": True}
        status = harness.call("GET", "/cyrrus/api/v1/setup/status").json()
        assert status["onboarded"] is True
        assert status["provider"]["configured"] is True
    finally:
        harness.close()


@pytest.mark.parametrize("body,code,status", [
    ({"service": "unknown", "model": "m"}, "invalid_service", 400),
    ({"service": "openai"}, "invalid_setup", 400),
    (["bad"], "invalid_body", 400),
])
def test_setup_post_validation(tmp_path, monkeypatch, body, code, status):
    monkeypatch.chdir(tmp_path)
    harness = DashboardHarness(_config(tmp_path, {"service": None}), _projector(tmp_path))
    try:
        response = harness.call("POST", "/cyrrus/api/v1/setup", body=body,
                                headers=_ui(harness))
        _error(response, status, code)
        assert not (tmp_path / "cyrrus.config.json").exists()
    finally:
        harness.close()


def test_write_routes_require_ui_token(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        response = harness.call("POST", "/cyrrus/api/v1/sessions/work/facts",
                                body={"key": "k", "value": "v"})
        _error(response, 403, "missing_ui_token")
    finally:
        harness.close()
