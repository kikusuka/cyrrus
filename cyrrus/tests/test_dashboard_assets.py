"""Every asset referenced by the dashboard index must resolve through /ui/."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest

import cyrrus
from cyrrus.config import validate_config
from cyrrus.dashboard_static import StaticSite
from dashboard_helpers import DashboardHarness


async def _llm(messages):
    return "unused"


def _config():
    return validate_config({
        "provider": {"base_url": "http://127.0.0.1:9/v1", "model": "test"},
        "gateway": {"host": "127.0.0.1"},
    })


def _projector(tmp_path):
    from cyrrus.projector import Projector

    return Projector(
        {"core_lamp": {"content": "Be concise."}},
        _llm,
        memory_db_path=str(tmp_path / "assets.sqlite"),
    )


class _References(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name.lower() in ("src", "href") and value:
                self.values.append(value)


_EXPECTED_TYPES = {
    ".css": "text/css",
    ".html": "text/html",
    ".htm": "text/html",
    ".ico": "image/x-icon",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".js": "text/javascript",
    ".json": "application/json",
    ".mjs": "text/javascript",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".txt": "text/plain",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}


def _assert_references_resolve(harness, web_root):
    index = (Path(web_root) / "index.html").read_text(encoding="utf-8")
    parser = _References()
    parser.feed(index)
    assert parser.values, "index.html must reference at least one asset"
    for reference in parser.values:
        if reference.startswith("#"):
            # A same-page fragment is never fetched, so it is not an asset.
            continue
        parts = urlsplit(reference)
        assert reference.startswith("/ui/") or parts.scheme or reference.startswith("//"), (
            "index.html has a bare relative reference %r; use /ui/ or an absolute URL"
            % reference
        )
        if not reference.startswith("/ui/"):
            continue
        path = parts.path
        if parts.query:
            path += "?" + parts.query
        response = harness.call("GET", path)
        assert response.status == 200, (reference, response.status, response.body[:200])
        suffix = Path(parts.path).suffix.lower()
        expected = _EXPECTED_TYPES.get(suffix)
        assert expected is not None, "test needs a content type for %r" % reference
        assert response.header("content-type").startswith(expected), (
            reference, response.headers)


def _write_site(root, index):
    root.mkdir(parents=True)
    (root / "index.html").write_text(index, encoding="utf-8")
    (root / "app.js").write_text("console.log('cyrrus');", encoding="utf-8")
    (root / "style.css").write_text("body { color: teal; }", encoding="utf-8")
    assets = root / "assets"
    assets.mkdir()
    (assets / "logo.svg").write_text(
        "<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    return root


_GOOD_INDEX = """<!doctype html>
<html><head>
<meta name="cyrrus-ui-token" content="PLACEHOLDER">
<link rel="stylesheet" href="/ui/style.css">
<script src="/ui/app.js"></script>
</head><body>
<img src="/ui/assets/logo.svg" alt="Cyrrus">
</body></html>
"""

_BAD_INDEX = """<!doctype html>
<html><head>
<meta name="cyrrus-ui-token" content="PLACEHOLDER">
<link rel="stylesheet" href="style.css">
<script src="/ui/app.js"></script>
</head><body></body></html>
"""


def _site_root(tmp_path):
    """Use the real frontend build when present, else an honest fixture."""
    packaged = Path(cyrrus.__file__).parent / "web"
    if (packaged / "index.html").is_file():
        return packaged
    return _write_site(tmp_path / "good-web", _GOOD_INDEX)


def test_every_index_asset_resolves_through_the_gateway(tmp_path):
    web = _site_root(tmp_path)
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(web)
        _assert_references_resolve(harness, web)
    finally:
        harness.close()


def test_asset_check_fails_on_a_bare_relative_reference(tmp_path):
    """The asset test must be able to fail before the real frontend lands."""
    web = _write_site(tmp_path / "bad-web", _BAD_INDEX)
    harness = DashboardHarness(_config(), _projector(tmp_path))
    try:
        harness.gateway.static_site = StaticSite(web)
        with pytest.raises(AssertionError, match="bare relative reference"):
            _assert_references_resolve(harness, web)
    finally:
        harness.close()
