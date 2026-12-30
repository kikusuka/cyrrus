"""The contract's curl examples must be real, runnable requests."""
import json
import os
import re
import shlex
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cyrrus.config import validate_config
from cyrrus.projector import Projector
from dashboard_helpers import DashboardHarness

DOCS = Path(__file__).resolve().parent.parent / "docs" / "DASHBOARD_API.md"

ENDPOINTS = [
    "/cyrrus/api/v1/capabilities",
    "/cyrrus/api/v1/overview",
    "/cyrrus/api/v1/sessions",
    "/cyrrus/api/v1/sessions/work/facts",
    "/cyrrus/api/v1/sessions/work/history",
    "/cyrrus/api/v1/sessions/work/export",
    "/cyrrus/api/v1/trace/last",
    "/cyrrus/api/v1/settings",
    "/cyrrus/api/v1/setup/status",
    "/cyrrus/api/v1/setup",
    "/v1/chat/completions",
]


def _examples():
    text = DOCS.read_text(encoding="utf-8")
    heading = re.search(r"^## Curl examples\s*$", text, re.MULTILINE)
    if heading is None:
        return []
    section = text[heading.end():]
    return [line.strip() for line in section.splitlines()
            if line.strip().startswith("curl ")]


def test_contract_has_real_curl_examples():
    text = DOCS.read_text(encoding="utf-8")
    assert re.search(r"^## Curl examples\s*$", text, re.MULTILINE), "no curl examples section"
    examples = _examples()
    assert len(examples) >= len(ENDPOINTS), "only %d curl examples" % len(examples)
    for endpoint in ENDPOINTS:
        assert any(endpoint in command for command in examples), (
            "no curl example for %s" % endpoint
        )
    assert all("http://127.0.0.1:8787" in command for command in examples), examples[:2]
    assert "X-Cyrrus-UI:" in " ".join(examples), "write examples must carry the UI token"
    assert "$UI_TOKEN" in text, "docs must explain where the UI token comes from"
    assert not re.search(r"https?://<[^>]+>", " ".join(examples)), "placeholder URLs are not real"


class _Upstream(ThreadingHTTPServer):
    daemon_threads = True


async def _llm(messages):
    return "unused"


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
            self.wfile.write(b'{"choices":[{"message":{"content":"Documented example response."}}]}')

    server = _Upstream(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_documented_curl_examples_run_against_live_gateway(tmp_path, monkeypatch):
    """Every documented command must actually succeed against a running gateway."""
    monkeypatch.chdir(tmp_path)
    upstream = _fake_upstream()
    config = validate_config({
        "provider": {"service": "ollama",
                     "base_url": "http://127.0.0.1:%d/v1" % upstream.server_address[1],
                     "model": "test-model"},
        "memory": {"db_path": str(tmp_path / "docs.sqlite")},
    })
    projector = Projector({"core_lamp": {"content": "Be concise."}}, _llm,
                          memory_db_path=str(tmp_path / "docs.sqlite"))
    harness = DashboardHarness(config, projector)
    token = harness.gateway.ui_token
    examples = _examples()
    try:
        assert examples, "no documented curl commands to run"
        for command in examples:
            argv = shlex.split(command)
            argv = [arg.replace("127.0.0.1:8787", "127.0.0.1:%d" % harness.port)
                    for arg in argv]
            argv = [arg.replace("$UI_TOKEN", token) for arg in argv]
            completed = subprocess.run(
                argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30
            )
            output = completed.stdout.decode("utf-8", "replace")
            assert completed.returncode == 0, (command, completed.stderr.decode("utf-8", "replace"))
            status = int(output.strip().rsplit("\n", 1)[-1])
            assert 200 <= status < 300, (command, status, output[-300:])
            payload = output.strip().rsplit("\n", 1)[0]
            if payload:
                json.loads(payload)
    finally:
        harness.close()
        upstream.shutdown()
        upstream.server_close()
