import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cyrrus.config import validate_config
from cyrrus.projector import Projector
from dashboard_helpers import DashboardHarness


async def _llm(messages):
    return "unused"


class _Upstream(ThreadingHTTPServer):
    daemon_threads = True


def _fake_upstream():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(length)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"choices":[{"message":{"content":"ok"}}]}')

    server = _Upstream(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _config(tmp_path, upstream):
    return validate_config({
        "provider": {"service": "ollama",
                     "base_url": "http://127.0.0.1:%d" % upstream.server_address[1],
                     "model": "test-model"},
        "memory": {"db_path": str(tmp_path / "trace-values.sqlite")},
    })


def _projector(tmp_path):
    return Projector(
        {"core_lamp": {"content": "Be concise."}},
        _llm,
        memory_db_path=str(tmp_path / "trace-values.sqlite"),
    )


def _ui(harness):
    return {"X-Cyrrus-UI": harness.gateway.ui_token}


def _seed(harness):
    async def run():
        await harness.gateway.projector.memory.upsert(
            "work", "user_location", "Lisbon", 2
        )

    asyncio.run(run())


def _chat(harness):
    response = harness.call("POST", "/v1/chat/completions", body={
        "model": "test-model",
        "messages": [{"role": "user", "content": "user location Lisbon TRACE_UNIQUE_9182"}],
    }, headers={"X-Cyrrus-Session": "work"})
    assert response.status == 200, (response.status, response.body[:300])


def test_trace_values_off_by_default_and_prompt_never_leaks(tmp_path):
    upstream = _fake_upstream()
    harness = DashboardHarness(_config(tmp_path, upstream), _projector(tmp_path))
    try:
        _seed(harness)
        _chat(harness)
        response = harness.call("GET", "/cyrrus/api/v1/trace/last")
        assert response.status == 200
        body = response.json()
        assert body["values_hidden"] is True
        assert all(candidate["value"] is None for candidate in body["candidates"]), body
        assert b"Lisbon" not in response.body
        assert b"TRACE_UNIQUE_9182" not in response.body
        assert "messages" not in body and "system_message" not in body
    finally:
        harness.close()
        upstream.shutdown()
        upstream.server_close()


def test_enabling_trace_values_exposes_recorded_fact_values(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    upstream = _fake_upstream()
    harness = DashboardHarness(_config(tmp_path, upstream), _projector(tmp_path))
    try:
        _seed(harness)
        setting = harness.call("PUT", "/cyrrus/api/v1/settings",
                               body={"memory": {"trace_values": True}},
                               headers=_ui(harness))
        assert setting.status == 200, (setting.status, setting.body[:300])
        assert harness.gateway.projector.trace_values is True
        assert harness.gateway.projector.memory.trace_values is True

        _chat(harness)
        response = harness.call("GET", "/cyrrus/api/v1/trace/last")
        assert response.status == 200, (response.status, response.body[:300])
        body = response.json()
        assert body["values_hidden"] is False, body
        values = [row["value"] for row in body["candidates"]]
        assert "Lisbon" in values, body
        assert b"TRACE_UNIQUE_9182" not in response.body
        assert set(body) == {
            "available", "session", "at", "injected_tokens", "values_hidden",
            "candidates", "knowledge",
        }, body
    finally:
        harness.close()
        upstream.shutdown()
        upstream.server_close()


def test_disabling_trace_values_remasks_existing_trace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    upstream = _fake_upstream()
    harness = DashboardHarness(_config(tmp_path, upstream), _projector(tmp_path))
    try:
        _seed(harness)
        assert harness.call("PUT", "/cyrrus/api/v1/settings",
                            body={"memory": {"trace_values": True}},
                            headers=_ui(harness)).status == 200
        _chat(harness)
        shown = harness.call("GET", "/cyrrus/api/v1/trace/last").json()
        assert any(row["value"] == "Lisbon" for row in shown["candidates"])

        hidden_setting = harness.call("PUT", "/cyrrus/api/v1/settings",
                                      body={"memory": {"trace_values": False}},
                                      headers=_ui(harness))
        assert hidden_setting.status == 200
        hidden = harness.call("GET", "/cyrrus/api/v1/trace/last")
        assert hidden.status == 200
        body = hidden.json()
        assert body["values_hidden"] is True
        assert all(row["value"] is None for row in body["candidates"]), body
        assert b"Lisbon" not in hidden.body
    finally:
        harness.close()
        upstream.shutdown()
        upstream.server_close()


def test_trace_last_keeps_prompt_safe_fields_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    upstream = _fake_upstream()
    harness = DashboardHarness(_config(tmp_path, upstream), _projector(tmp_path))
    try:
        _seed(harness)
        assert harness.call("PUT", "/cyrrus/api/v1/settings",
                            body={"memory": {"trace_values": True}},
                            headers=_ui(harness)).status == 200
        _chat(harness)
        body = harness.call("GET", "/cyrrus/api/v1/trace/last").json()
        allowed = {"rank", "key", "value", "score", "included", "reason"}
        assert all(set(row) == allowed for row in body["candidates"]), body
        assert "prompt" not in json.dumps(body).lower()
        assert "TRACE_UNIQUE_9182" not in json.dumps(body)
    finally:
        harness.close()
        upstream.shutdown()
        upstream.server_close()
