import asyncio
import json
import queue
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from cyrrus import dashboard_api
from cyrrus.config import validate_config
from cyrrus.projector import Projector
from dashboard_helpers import DashboardHarness


async def _llm(messages):
    return "unused"


class _Upstream(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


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
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    server.thread = thread
    return server


def _config(upstream=None, api_key_env=None, key=None):
    base = "http://127.0.0.1:%s/v1" % upstream.server_address[1] if upstream else "http://127.0.0.1:9/v1"
    config = validate_config({
        "provider": {"service": "ollama", "base_url": base, "model": "test-model"},
    })
    if api_key_env:
        config["gateway"]["api_key_env"] = api_key_env
    return config


def _projector(tmp_path):
    return Projector(
        {"core_lamp": {"content": "Be concise."}},
        _llm,
        memory_db_path=str(tmp_path / "reads.sqlite"),
    )


def _seed(harness):
    vault = harness.gateway.projector.memory

    async def run():
        await vault.upsert("work", "user_location", "Lisbon", 2)
        await vault.upsert("work", "user_location", "Porto", 2)
        await vault.upsert("work", "friend_city", "Berlin", 2)
        await vault.upsert("other", "user_pet", "cat named Miso", 2)

    asyncio.run(run())


def _chat(harness, session="work"):
    return harness.call("POST", "/v1/chat/completions", body={
        "model": "test-model",
        "messages": [{"role": "user", "content": "Porto location UNIQUE_PROMPT_TOKEN"}],
    }, headers={"X-Cyrrus-Session": session})


def test_capabilities_exact(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        response = harness.call("GET", "/cyrrus/api/v1/capabilities")
        assert response.status == 200, (response.status, response.body[:200])
        assert response.json() == {
            "version": "0.3.0",
            "features": {"trace": True, "hybrid": False, "auth": False, "setup": True},
        }
    finally:
        harness.close()


def test_overview_shape_and_counts(tmp_path):
    upstream = _fake_upstream()
    harness = DashboardHarness(_config(upstream), _projector(tmp_path))
    try:
        _seed(harness)
        chat = _chat(harness)
        assert chat.status == 200, (chat.status, chat.body[:200])
        response = harness.call("GET", "/cyrrus/api/v1/overview")
        assert response.status == 200, (response.status, response.body[:200])
        body = response.json()
        assert set(body) == {"gateway", "counts", "tokens", "provider"}
        assert set(body["gateway"]) == {"host", "port", "uptime_s", "auth", "mode"}
        assert body["gateway"]["host"] == "127.0.0.1"
        assert body["gateway"]["port"] == harness.port
        assert body["gateway"]["auth"] is False
        assert body["gateway"]["mode"] == "inject"
        assert isinstance(body["gateway"]["uptime_s"], int)
        assert set(body["counts"]) == {"sessions", "facts_active", "facts_superseded"}
        assert body["counts"]["sessions"] == 2
        assert body["counts"]["facts_active"] == 3
        assert body["counts"]["facts_superseded"] == 1
        assert set(body["tokens"]) == {"last_turn_injected", "avg_injected_per_turn", "turns_seen"}
        assert body["tokens"]["turns_seen"] == 1
        assert body["tokens"]["last_turn_injected"] > 0
        assert isinstance(body["tokens"]["avg_injected_per_turn"], float)
        assert set(body["provider"]) == {"service", "model", "configured"}
        assert body["provider"]["service"] == "ollama"
        assert body["provider"]["model"] == "test-model"
        assert body["provider"]["configured"] is True
    finally:
        harness.close()
        upstream.shutdown()
        upstream.server_close()


def test_sessions_shape_and_activity(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        _seed(harness)
        response = harness.call("GET", "/cyrrus/api/v1/sessions")
        assert response.status == 200, (response.status, response.body[:200])
        items = response.json()["items"]
        assert set(response.json()) == {"items"}
        by_id = {item["id"]: item for item in items}
        assert set(by_id) >= {"work", "other"}
        work = by_id["work"]
        assert set(work) == {"id", "facts_active", "last_active", "activity_30d"}
        assert work["facts_active"] == 2
        assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", work["last_active"])
        assert len(work["activity_30d"]) == 30
        assert all(isinstance(value, int) and value >= 0 for value in work["activity_30d"])
    finally:
        harness.close()


def test_facts_search_pagination_and_superseded(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        _seed(harness)
        base = "/cyrrus/api/v1/sessions/work/facts"
        plain = harness.call("GET", base)
        assert plain.status == 200, (plain.status, plain.body[:200])
        body = plain.json()
        assert set(body) == {"total", "items"}
        assert body["total"] == 2
        assert set(body["items"][0]) == {"key", "value", "updated_at", "valid_at", "invalid_at"}
        assert body["items"][0]["invalid_at"] is None

        superseded = harness.call("GET", base + "?include_superseded=1")
        assert superseded.json()["total"] == 3

        searched = harness.call("GET", base + "?q=friend")
        assert searched.status == 200
        assert any(item["key"] == "friend_city" for item in searched.json()["items"])

        paged = harness.call("GET", base + "?limit=1&offset=1")
        assert paged.json()["total"] == 2
        assert len(paged.json()["items"]) == 1

        too_large = harness.call("GET", base + "?limit=201")
        assert too_large.status == 400
        assert too_large.json()["error"]["code"] == "invalid_query"
    finally:
        harness.close()


def test_history_shape(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        _seed(harness)
        response = harness.call("GET", "/cyrrus/api/v1/sessions/work/history?key=user_location")
        assert response.status == 200, (response.status, response.body[:200])
        body = response.json()
        assert set(body) == {"key", "versions"}
        assert body["key"] == "user_location"
        assert [item["value"] for item in body["versions"]] == ["Lisbon", "Porto"]
        for version in body["versions"]:
            assert set(version) == {"value", "valid_at", "invalid_at"}
    finally:
        harness.close()


def test_trace_last_unavailable_is_exact(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        response = harness.call("GET", "/cyrrus/api/v1/trace/last")
        assert response.status == 200
        assert response.json() == {"available": False, "reason": "no_requests_yet"}
    finally:
        harness.close()


REASON_CODES = {
    "top_score",
    "included",
    "pinned",
    "below_relative_floor",
    "below_threshold",
    "below_limit",
    "dropped_from_tray_over_budget",
    "over_fact_cap",
    "ghost_expired",
    "other",
}


def test_trace_reason_codes_are_a_closed_set_and_unknown_maps_to_other(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.traces.append({
            "session": "work",
            "_at": time.time(),
            "_injected_tokens": 1,
            "candidates": [
                {"key": "a", "included": True, "score": 1.0, "reason": "included"},
                {"key": "b", "included": True, "score": 0.9, "reason": "pinned"},
                {"key": "c", "included": True, "score": 0.8, "reason": "engine_private"},
                {"key": "d", "included": False, "score": 0.1,
                 "dropped_reason": "below_relative_floor"},
                {"key": "e", "included": False, "score": 0.1,
                 "dropped_reason": "below_threshold"},
                {"key": "f", "included": False, "score": 0.1,
                 "dropped_reason": "below_limit"},
                {"key": "g", "included": False, "score": 0.1,
                 "dropped_reason": "over token budget"},
                {"key": "h", "included": False, "score": 0.1,
                 "dropped_reason": "over fact cap"},
                {"key": "i", "included": False, "score": 0.1,
                 "dropped_reason": "totally_unknown"},
            ],
        })
        body = harness.call("GET", "/cyrrus/api/v1/trace/last").json()
        reasons = [row["reason"] for row in body["candidates"]]
        assert reasons == [
            "top_score", "pinned", "other", "below_relative_floor",
            "below_threshold", "below_limit", "dropped_from_tray_over_budget",
            "over_fact_cap", "other",
        ], reasons
        assert set(reasons) <= REASON_CODES
    finally:
        harness.close()


def test_trace_last_after_chat_is_prompt_safe(tmp_path):
    upstream = _fake_upstream()
    harness = DashboardHarness(_config(upstream), _projector(tmp_path))
    try:
        _seed(harness)
        assert _chat(harness).status == 200
        response = harness.call("GET", "/cyrrus/api/v1/trace/last")
        assert response.status == 200, (response.status, response.body[:200])
        body = response.json()
        assert set(body) == {"available", "session", "at", "injected_tokens", "values_hidden", "candidates", "knowledge"}
        assert body["available"] is True
        assert body["session"] == "work"
        assert body["values_hidden"] is True
        assert isinstance(body["injected_tokens"], int)
        assert body["candidates"]
        for index, candidate in enumerate(body["candidates"], 1):
            assert set(candidate) == {"rank", "key", "value", "score", "included", "reason"}
            assert candidate["rank"] == index
            assert candidate["value"] is None
            assert isinstance(candidate["included"], bool)
        assert b"UNIQUE_PROMPT_TOKEN" not in response.body
        assert b"Lisbon" not in response.body
        assert b"Porto" not in response.body
    finally:
        harness.close()
        upstream.shutdown()
        upstream.server_close()


def test_settings_get_exact_shape_and_key_set_flag(tmp_path, monkeypatch):
    monkeypatch.setenv("CYRRUS_READS_PROVIDER_KEY", "provider-secret-abc")
    config = _config()
    config["provider"]["api_key_env"] = "CYRRUS_READS_PROVIDER_KEY"
    harness = DashboardHarness(config, _projector(tmp_path))
    try:
        response = harness.call("GET", "/cyrrus/api/v1/settings")
        assert response.status == 200, (response.status, response.body[:200])
        body = response.json()
        assert set(body) == {"memory", "provider", "gateway"}
        assert set(body["memory"]) == {"min_relative_score", "max_df_fraction",
                                       "trace_values", "retrieval", "profile_keys"}
        assert body["memory"] == {
            "min_relative_score": 0.5, "max_df_fraction": 0.5,
            "trace_values": False, "retrieval": "bm25", "profile_keys": None,
        }
        assert set(body["provider"]) == {"service", "base_url", "model", "api_key"}
        assert body["provider"]["api_key"] == {"set": True}
        assert set(body["gateway"]) == {"mode", "session"}
        assert body["gateway"] == {"mode": "inject", "session": "default"}
        assert b"provider-secret-abc" not in response.body
    finally:
        harness.close()


def test_slow_dashboard_read_does_not_block_chat(tmp_path, monkeypatch):
    upstream = _fake_upstream()
    harness = DashboardHarness(_config(upstream), _projector(tmp_path))
    results = queue.Queue()

    def slow_overview():
        results.put(harness.call("GET", "/cyrrus/api/v1/overview"))

    original = dashboard_api._gateway_snapshot

    def slow_snapshot(gateway):
        time.sleep(0.8)
        return original(gateway)

    monkeypatch.setattr(dashboard_api, "_gateway_snapshot", slow_snapshot)
    worker = threading.Thread(target=slow_overview, daemon=True)
    try:
        worker.start()
        time.sleep(0.05)
        started = time.monotonic()
        chat = _chat(harness)
        elapsed = time.monotonic() - started
        assert chat.status == 200, (chat.status, chat.body[:200])
        assert elapsed < 0.6, "chat waited %.2fs for the slow dashboard read" % elapsed
        overview = results.get(timeout=10)
        assert overview.status == 200, (overview.status, overview.body[:200])
    finally:
        worker.join(timeout=10)
        harness.close()
        upstream.shutdown()
        upstream.server_close()
