"""Concurrency and stability checks for the dashboard API (stdlib only)."""
import http.client
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from cyrrus import dashboard_api
from cyrrus.config import get_user_config_dir, validate_config
from cyrrus.projector import Projector
from dashboard_helpers import DashboardHarness


async def _llm(messages):
    return "unused"


class _Upstream(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64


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


def _config(tmp_path):
    return validate_config({
        "provider": {"service": "ollama", "base_url": "http://127.0.0.1:9/v1",
                     "model": "test-model"},
        "memory": {"db_path": str(tmp_path / "concurrency.sqlite")},
    })


def _projector(tmp_path):
    return Projector(
        {"core_lamp": {"content": "Be concise."}},
        _llm,
        memory_db_path=str(tmp_path / "concurrency.sqlite"),
    )


def _ui(harness):
    return {"X-Cyrrus-UI": harness.gateway.ui_token}


def _fire(harness, requests, timeout=30):
    """Run (method, path, body, headers) tuples at once; return results in order."""
    count = len(requests)
    barrier = threading.Barrier(count, timeout=timeout)
    results = [None] * count

    def worker(index, method, path, body, headers):
        try:
            barrier.wait()
        except threading.BrokenBarrierError:
            return
        try:
            results[index] = harness.call(method, path, body=body,
                                           headers=headers, timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - the caller asserts on this bucket
            results[index] = exc

    threads = [threading.Thread(target=worker, args=(index,) + tuple(request))
               for index, request in enumerate(requests)]
    previous = sys.getswitchinterval()
    sys.setswitchinterval(1e-4)
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=timeout)
    finally:
        sys.setswitchinterval(previous)
    assert not any(thread.is_alive() for thread in threads), "a request thread hung"
    return results


def test_concurrent_settings_puts_are_not_lost(tmp_path, monkeypatch):
    """Overlapping PUTs must compose, not let the last writer clobber the rest."""
    monkeypatch.chdir(tmp_path)
    real_save = dashboard_api.save_user_config

    def slow_save(config):
        time.sleep(0.02)  # widen the read-modify-write window deterministically
        return real_save(config)

    monkeypatch.setattr(dashboard_api, "save_user_config", slow_save)
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    updates = [
        {"memory": {"min_relative_score": 0.55}},
        {"memory": {"max_df_fraction": 0.66}},
        {"memory": {"trace_values": True}},
        {"gateway": {"mode": "manage", "session": "desk"}},
        {"provider": {"model": "gpt-4.1"}},
    ]
    try:
        responses = _fire(harness, [
            ("PUT", "/cyrrus/api/v1/settings", body, _ui(harness))
            for body in updates
        ])
        assert all(getattr(item, "status", None) == 200 for item in responses), [
            getattr(item, "status", repr(item)) for item in responses
        ]

        settings = harness.call("GET", "/cyrrus/api/v1/settings").json()
        assert settings["memory"]["min_relative_score"] == 0.55, settings
        assert settings["memory"]["max_df_fraction"] == 0.66, settings
        assert settings["memory"]["trace_values"] is True, settings
        assert settings["gateway"] == {"mode": "manage", "session": "desk"}, settings
        assert settings["provider"]["model"] == "gpt-4.1", settings

        saved = json.loads((get_user_config_dir() / "cyrrus.config.json").read_text(
            encoding="utf-8"))
        assert saved["memory"]["min_relative_score"] == 0.55, saved
        assert saved["memory"]["max_df_fraction"] == 0.66, saved
        assert saved["gateway"]["session"] == "desk", saved
    finally:
        harness.close()


def test_concurrent_fact_writes_have_exact_final_count(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    try:
        responses = _fire(harness, [
            ("POST", "/cyrrus/api/v1/sessions/work/facts",
             {"key": "fact_%02d" % index, "value": "value %d" % index}, _ui(harness))
            for index in range(20)
        ])
        assert all(getattr(item, "status", None) == 201 for item in responses), [
            getattr(item, "status", repr(item)) for item in responses
        ]
        listed = harness.call(
            "GET", "/cyrrus/api/v1/sessions/work/facts?limit=200"
        ).json()
        assert listed["total"] == 20, listed["total"]
        assert len(listed["items"]) == 20
        assert len({row["key"] for row in listed["items"]}) == 20
    finally:
        harness.close()


def test_concurrent_dashboard_reads_all_succeed(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    paths = [
        "/cyrrus/api/v1/capabilities",
        "/cyrrus/api/v1/overview",
        "/cyrrus/api/v1/sessions",
        "/cyrrus/api/v1/settings",
        "/cyrrus/api/v1/trace/last",
    ] * 6
    try:
        responses = _fire(harness, [("GET", path, None, {}) for path in paths])
        assert all(getattr(item, "status", None) == 200 for item in responses), [
            getattr(item, "status", repr(item)) for item in responses
        ]
        assert all("error" not in item.json() for item in responses)
    finally:
        harness.close()


def test_slow_dashboard_probe_does_not_delay_chat(tmp_path, monkeypatch):
    upstream = _fake_upstream()
    config = _config(tmp_path)
    config["provider"]["base_url"] = "http://127.0.0.1:%d/v1" % upstream.server_address[1]
    harness = DashboardHarness(config, _projector(tmp_path))

    def slow_probe():
        time.sleep(0.6)
        return []

    monkeypatch.setattr(dashboard_api, "_setup_probe", slow_probe)
    try:
        started_probe = threading.Event()
        outcome = {}

        def probe():
            started_probe.set()
            outcome["response"] = harness.call(
                "GET", "/cyrrus/api/v1/setup/status", timeout=10
            )

        thread = threading.Thread(target=probe, daemon=True)
        thread.start()
        assert started_probe.wait(2)
        time.sleep(0.05)  # let the handler hand the probe to the dashboard pool

        begin = time.monotonic()
        chat = harness.call("POST", "/v1/chat/completions", body={
            "model": "test-model",
            "messages": [{"role": "user", "content": "hello"}],
        }, headers={"X-Cyrrus-Session": "work"}, timeout=10)
        elapsed = time.monotonic() - begin
        assert chat.status == 200, (chat.status, chat.body[:300])
        assert elapsed < 0.5, "chat waited %.2fs for the dashboard probe" % elapsed

        thread.join(timeout=10)
        assert not thread.is_alive()
        assert outcome["response"].status == 200
        assert outcome["response"].json()["detected"] == []
    finally:
        harness.close()
        upstream.shutdown()
        upstream.server_close()


def test_close_after_dashboard_requests_leaves_no_live_threads(tmp_path):
    harness = DashboardHarness(_config(tmp_path), _projector(tmp_path))
    assert harness.call("GET", "/cyrrus/api/v1/overview").status == 200
    assert harness.call("GET", "/cyrrus/api/v1/setup/status").status == 200
    gateway = harness.gateway
    before = set(thread.name for thread in threading.enumerate())
    harness.close()
    after = set(thread.name for thread in threading.enumerate())
    assert not (after - before) & {"cyrrus-event-loop", "cyrrus-dashboard"}, (
        "gateway threads still alive after close", after - before
    )
    with pytest.raises(RuntimeError):
        gateway.run_dashboard(lambda: 1)
