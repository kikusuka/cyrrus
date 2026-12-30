import hmac
import logging
import socket
import time

import pytest

from cyrrus import dashboard_api
from cyrrus.config import validate_config
from cyrrus.projector import Projector
from dashboard_helpers import DashboardHarness


AUTH_ENV = "CYRRUS_DASHBOARD_TEST_KEY"
AUTH_KEY = "dashboard-bearer-secret-9f3a"


async def _llm(messages):
    return "unused"


def _config(api_key_env=None):
    config = validate_config({"provider": {"base_url": "http://127.0.0.1:9/v1", "model": "test"}})
    if api_key_env:
        config["gateway"]["api_key_env"] = api_key_env
    return config


def _projector(tmp_path):
    return Projector(
        {"core_lamp": {"content": "Be concise."}},
        _llm,
        memory_db_path=str(tmp_path / "security.sqlite"),
    )


def _host(harness, name="127.0.0.1"):
    return "%s:%s" % (name, harness.port)


def _origin(harness):
    return "http://127.0.0.1:%s" % harness.port


def _ui_headers(harness, token=None):
    return {
        "X-Cyrrus-UI": harness.gateway.ui_token if token is None else token,
        "Origin": _origin(harness),
    }


def _assert_error(response, status, code):
    assert response.status == status, (response.status, response.body[:300])
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
    assert response.header("content-type").startswith("application/json")
    assert "utf-8" in response.header("content-type").lower()


def test_foreign_host_is_rejected(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        response = harness.call("GET", "/cyrrus/api/v1/capabilities",
                                host="evil.example:9999")
        _assert_error(response, 403, "invalid_host")
    finally:
        harness.close()


@pytest.mark.parametrize("name", ["127.0.0.1", "localhost"])
def test_loopback_hosts_are_accepted(tmp_path, name):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        response = harness.call("GET", "/cyrrus/api/v1/capabilities",
                                host=_host(harness, name))
        assert response.status != 403, (response.status, response.body[:200])
    finally:
        harness.close()


@pytest.mark.parametrize("token,code", [
    (None, "missing_ui_token"),
    ("wrong-token", "invalid_ui_token"),
])
def test_ui_token_required_and_compared(tmp_path, token, code):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        headers = {"Origin": _origin(harness)}
        if token is not None:
            headers["X-Cyrrus-UI"] = token
        response = harness.call("POST", "/cyrrus/api/v1/unknown",
                                body={}, headers=headers)
        _assert_error(response, 403, code)
    finally:
        harness.close()


def test_foreign_origin_is_rejected(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        headers = {"X-Cyrrus-UI": harness.gateway.ui_token,
                   "Origin": "http://evil.example"}
        response = harness.call("POST", "/cyrrus/api/v1/unknown",
                                body={}, headers=headers)
        _assert_error(response, 403, "invalid_origin")
    finally:
        harness.close()


def test_bearer_required_for_dashboard_api_only(tmp_path, monkeypatch):
    monkeypatch.setenv(AUTH_ENV, AUTH_KEY)
    harness = DashboardHarness(_config(AUTH_ENV), _projector(tmp_path))
    try:
        missing = harness.call("GET", "/cyrrus/api/v1/capabilities")
        _assert_error(missing, 401, "unauthorized")

        valid = harness.call("GET", "/cyrrus/api/v1/capabilities",
                             headers={"Authorization": "Bearer " + AUTH_KEY})
        assert valid.status != 401, (valid.status, valid.body[:200])

        health = harness.call("GET", "/health", host="evil.example:9999")
        assert health.status == 200, (health.status, health.body[:200])
    finally:
        harness.close()


def test_valid_non_get_request_reaches_routing(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        response = harness.call("POST", "/cyrrus/api/v1/unknown",
                                body={}, headers=_ui_headers(harness))
        # The security layer passes; routing then reports the unknown route.
        assert response.status in (404, 405), (response.status, response.body[:200])
        body = response.json()
        assert set(body) == {"error"}
        assert set(body["error"]) == {"code", "message"}
        assert body["error"]["code"] in ("not_found", "method_not_allowed")
    finally:
        harness.close()


def test_invalid_json_is_400_without_stack_trace(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        response = harness.call("POST", "/cyrrus/api/v1/unknown",
                                body=b"{not json", headers=_ui_headers(harness))
        _assert_error(response, 400, "invalid_json")
        assert b"Traceback" not in response.body
    finally:
        harness.close()


def test_oversized_body_is_413_without_stack_trace(tmp_path, monkeypatch):
    monkeypatch.setattr("cyrrus.gateway.MAX_BODY", 128)
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        response = harness.call("POST", "/cyrrus/api/v1/unknown",
                                body=b"x" * 512, headers=_ui_headers(harness))
        _assert_error(response, 413, "body_too_large")
        assert b"Traceback" not in response.body
    finally:
        harness.close()


def test_errors_never_echo_secrets(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv(AUTH_ENV, AUTH_KEY)
    harness = DashboardHarness(_config(AUTH_ENV), _projector(tmp_path))
    try:
        harness.gateway.ui_token = "ui-token-do-not-echo-1234"
        caplog.set_level(logging.DEBUG)
        responses = [
            harness.call("GET", "/cyrrus/api/v1/capabilities",
                         headers={"Authorization": "Bearer wrong-bearer-value"}),
            harness.call("POST", "/cyrrus/api/v1/unknown", body={},
                         headers={"X-Cyrrus-UI": "wrong-ui-value",
                                  "Origin": _origin(harness),
                                  "Authorization": "Bearer " + AUTH_KEY}),
        ]
        for response in responses:
            assert AUTH_KEY.encode() not in response.body
            assert b"ui-token-do-not-echo-1234" not in response.body
        assert AUTH_KEY not in caplog.text
        assert "ui-token-do-not-echo-1234" not in caplog.text
    finally:
        harness.close()


def test_ui_token_is_random_urlsafe_and_compared_in_constant_time(tmp_path, monkeypatch):
    generated = []
    original_generate = dashboard_api.secrets.token_urlsafe
    monkeypatch.setattr(
        dashboard_api.secrets, "token_urlsafe",
        lambda length=32: (generated.append(length), original_generate(length))[1],
    )
    compared = []
    original_compare = hmac.compare_digest
    monkeypatch.setattr(
        dashboard_api.hmac, "compare_digest",
        lambda left, right: (compared.append((left, right)),
                             original_compare(left, right))[1],
    )
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        assert generated, "token_urlsafe was not called"
        assert len(harness.gateway.ui_token) >= 32
        response = harness.call("POST", "/cyrrus/api/v1/unknown", body={},
                                headers={"X-Cyrrus-UI": "nope",
                                         "Origin": _origin(harness)})
        _assert_error(response, 403, "invalid_ui_token")
        assert compared, "hmac.compare_digest was not called"
    finally:
        harness.close()


@pytest.mark.parametrize("path", [
    "/cyrrus/api/v1/capabilities",
    "/cyrrus/api/v1/unknown",
])
def test_no_cors_headers_on_dashboard_responses(tmp_path, path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        good = harness.call("GET", path)
        bad = harness.call("GET", path, host="evil.example:9999")
        for response in (good, bad):
            assert not [key for key in response.headers
                        if key.startswith("access-control-")], response.headers
    finally:
        harness.close()


def test_ui_token_is_regenerated_per_gateway_and_never_logged(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    first = DashboardHarness(_config(), _projector(tmp_path))
    try:
        first_token = first.gateway.ui_token
        response = first.call("GET", "/")
        assert response.status == 200
        assert first_token in response.body.decode("utf-8")
    finally:
        first.close()

    second = DashboardHarness(_config(), _projector(tmp_path))
    try:
        second_token = second.gateway.ui_token
        response = second.call("GET", "/")
        assert response.status == 200
        assert second_token in response.body.decode("utf-8")
    finally:
        second.close()

    assert first_token != second_token
    assert first_token not in caplog.text
    assert second_token not in caplog.text


def test_mismatched_content_length_times_out_instead_of_hanging(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        request = (
            "POST /cyrrus/api/v1/unknown HTTP/1.1\r\n"
            "Host: 127.0.0.1:%d\r\n"
            "Origin: http://127.0.0.1:%d\r\n"
            "X-Cyrrus-UI: %s\r\n"
            "Content-Type: application/json\r\n"
            "Content-Length: 64\r\n"
            "Connection: close\r\n\r\n"
            '{"x":'
        ) % (harness.port, harness.port, harness.gateway.ui_token)
        sock = socket.create_connection(("127.0.0.1", harness.port), timeout=8)
        try:
            sock.settimeout(8)
            started = time.monotonic()
            sock.sendall(request.encode("ascii"))
            chunks = []
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                chunks.append(chunk)
            elapsed = time.monotonic() - started
        finally:
            sock.close()
        raw = b"".join(chunks)
        status_line = raw.split(b"\r\n", 1)[0]
        assert b" 408 " in status_line, status_line
        assert b'"body_timeout"' in raw, raw[:200]
        assert elapsed < 7.5, elapsed
    finally:
        harness.close()
