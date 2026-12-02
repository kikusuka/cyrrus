import os
import re
import subprocess

import pytest

from cyrrus.config import validate_config
from cyrrus.dashboard_static import StaticSite
from cyrrus.gateway import Gateway
from dashboard_helpers import DashboardHarness


async def _llm(messages):
    return "unused"


def _config(ui_enabled=None, host="127.0.0.1", api_key_env=None):
    config = validate_config({
        "provider": {"base_url": "http://127.0.0.1:9/v1", "model": "test"},
        "gateway": {"host": host},
    })
    if api_key_env:
        config["gateway"]["api_key_env"] = api_key_env
    if ui_enabled is not None:
        config["gateway"]["ui"] = {"enabled": ui_enabled}
    return config


def _projector(tmp_path):
    from cyrrus.projector import Projector

    return Projector(
        {"core_lamp": {"content": "Be concise."}},
        _llm,
        memory_db_path=str(tmp_path / "static.sqlite"),
    )


def _web_dir(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text(
        "<!doctype html><html><head>"
        '<meta name="cyrrus-ui-token" content="PLACEHOLDER">'
        "<title>Cyrrus</title></head><body>ui</body></html>",
        encoding="utf-8",
    )
    (web / "app.js").write_text("console.log('cyrrus');", encoding="utf-8")
    (web / "style.css").write_text("body { color: teal; }", encoding="utf-8")
    assets = web / "assets"
    assets.mkdir()
    (assets / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    return web


def _static_headers(response):
    assert response.header("content-security-policy") == "default-src 'self'"
    assert response.header("x-content-type-options") == "nosniff"
    assert response.header("referrer-policy") == "no-referrer"
    assert not [key for key in response.headers if key.startswith("access-control-")]


def test_index_get_injects_token_and_security_headers(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(_web_dir(tmp_path))
        response = harness.call("GET", "/")
        assert response.status == 200, (response.status, response.body[:200])
        assert response.header("content-type").startswith("text/html")
        assert "utf-8" in response.header("content-type").lower()
        _static_headers(response)
        assert response.header("etag") or response.header("last-modified")
        token = harness.gateway.ui_token
        expected = '<meta name="cyrrus-ui-token" content="%s">' % token
        assert expected in response.body.decode("utf-8")
        assert "PLACEHOLDER" not in response.body.decode("utf-8")
    finally:
        harness.close()


@pytest.mark.parametrize("path,expected_type,needle", [
    ("/ui/app.js", "text/javascript", b"cyrrus"),
    ("/ui/style.css", "text/css", b"teal"),
    ("/ui/assets/logo.svg", "image/svg+xml", b"<svg"),
])
def test_static_assets_have_correct_mime_types(tmp_path, path, expected_type, needle):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(_web_dir(tmp_path))
        response = harness.call("GET", path)
        assert response.status == 200, (path, response.status, response.body[:200])
        assert response.header("content-type").startswith(expected_type), response.headers
        assert needle in response.body
        _static_headers(response)
    finally:
        harness.close()


def test_head_supported_without_body(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(_web_dir(tmp_path))
        head = harness.call("HEAD", "/")
        get = harness.call("GET", "/")
        assert head.status == 200
        assert head.body == b""
        assert head.header("content-length") == get.header("content-length")
        _static_headers(head)
    finally:
        harness.close()


def test_builtin_placeholder_served_when_web_folder_missing(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(tmp_path / "no-web-here")
        response = harness.call("GET", "/")
        assert response.status == 200, (response.status, response.body[:200])
        body = response.body.decode("utf-8")
        assert '<meta name="cyrrus-ui-token" content="%s">' % harness.gateway.ui_token in body
        assert "Cyrrus" in body
        assert "http://" not in body.replace("http://www.w3.org", "")
        _static_headers(response)
    finally:
        harness.close()


@pytest.mark.parametrize("path", [
    "/ui/../secret.txt",
    "/ui/%2e%2e/secret.txt",
    "/ui/..\\secret.txt",
    "/ui/%2e%2e%5csecret.txt",
    "/ui/C:/secret.txt",
    "/ui//secret.txt",
    "/ui/%2fsecret.txt",
])
def test_path_traversal_attempts_are_rejected(tmp_path, path):
    web = _web_dir(tmp_path)
    (tmp_path / "secret.txt").write_text("SECRET-DO-NOT-SERVE", encoding="utf-8")
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(web)
        response = harness.call("GET", path)
        assert response.status in (400, 403, 404), (path, response.status)
        assert b"SECRET-DO-NOT-SERVE" not in response.body
    finally:
        harness.close()


def test_symlink_outside_web_root_is_rejected(tmp_path):
    web = _web_dir(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("SYMLINK-SECRET", encoding="utf-8")
    link = web / "escape"
    try:
        os.symlink(outside, link, target_is_directory=True)
    except OSError:
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
            capture_output=True, check=False,
        )
        if result.returncode != 0:
            pytest.skip("this Windows account cannot create symlinks or junctions")
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(web)
        response = harness.call("GET", "/ui/escape/secret.txt")
        assert response.status in (400, 403, 404), (response.status, response.body[:200])
        assert b"SYMLINK-SECRET" not in response.body
    finally:
        harness.close()


def test_wrong_host_rejected_for_static_root(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(_web_dir(tmp_path))
        response = harness.call("GET", "/", host="attacker.example:1234")
        assert response.status == 403
        assert response.json()["error"]["code"] == "invalid_host"
    finally:
        harness.close()


def test_ui_defaults_and_explicit_disable(tmp_path, monkeypatch):
    loopback = DashboardHarness(_config(), _projector(tmp_path))
    try:
        assert loopback.gateway.options["ui"]["enabled"] is True
    finally:
        loopback.close()

    off_loopback = validate_config({"gateway": {"host": "0.0.0.0"}})
    gateway = Gateway(off_loopback, projector=_projector(tmp_path))
    try:
        assert gateway.options["ui"]["enabled"] is False
    finally:
        gateway.close(timeout=0)


def test_ui_enabled_default_with_api_key_on_public_bind(tmp_path, monkeypatch):
    monkeypatch.setenv("CYRRUS_DASHBOARD_UI_KEY", "ui-key-value")
    config = _config(host="0.0.0.0", api_key_env="CYRRUS_DASHBOARD_UI_KEY")
    harness = DashboardHarness(config, _projector(tmp_path), host="0.0.0.0")
    try:
        assert harness.gateway.options["ui"]["enabled"] is True
    finally:
        harness.close()


def test_explicitly_disabled_ui_returns_404(tmp_path):
    harness = DashboardHarness(_config(ui_enabled=False), _projector(tmp_path))
    try:
        response = harness.call("GET", "/")
        assert response.status == 404, (response.status, response.body[:200])
        assert response.json()["error"]["code"] == "ui_disabled"
    finally:
        harness.close()


def test_token_tag_is_replaced_not_appended(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        web = _web_dir(tmp_path)
        harness.gateway.static_site = StaticSite(web)
        body = harness.call("GET", "/").body.decode("utf-8")
        assert len(re.findall(r'name="cyrrus-ui-token"', body)) == 1
        assert harness.gateway.ui_token in body
    finally:
        harness.close()


def test_ui_without_trailing_slash_serves_the_index(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(_web_dir(tmp_path))
        response = harness.call("GET", "/ui")
        assert response.status == 200, (response.status, response.body[:200])
        assert response.header("content-type").startswith("text/html")
        assert harness.gateway.ui_token in response.body.decode("utf-8")
    finally:
        harness.close()


def test_unknown_ui_file_is_a_json_404(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(_web_dir(tmp_path))
        response = harness.call("GET", "/ui/not-a-real-asset.js")
        assert response.status == 404, (response.status, response.body[:200])
        assert response.header("content-type").startswith("application/json")
        assert response.json()["error"]["code"] == "file_not_found"
        assert b"Traceback" not in response.body
    finally:
        harness.close()


def test_etag_revalidation_returns_304(tmp_path):
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(_web_dir(tmp_path))
        first = harness.call("GET", "/ui/app.js")
        etag = first.header("etag")
        assert etag and etag.startswith('"') and etag.endswith('"'), first.headers
        assert first.header("cache-control") is None, first.headers
        cached = harness.call("GET", "/ui/app.js", headers={"If-None-Match": etag})
        assert cached.status == 304, (cached.status, cached.body[:200])
        assert cached.body == b""
        assert cached.header("etag") == etag
    finally:
        harness.close()
