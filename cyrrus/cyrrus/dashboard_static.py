"""Static dashboard files served by the gateway, with a built-in fallback.

Only the standard library is used.  The package ``cyrrus/web/`` folder is
owned by the frontend developer and may not exist yet, in which case a small
placeholder page is returned so the gateway is still usable.
"""
from __future__ import annotations

import hashlib
import os
import re
from email.utils import formatdate
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .dashboard_api import ApiResponse, DashboardError

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}

_MIME = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".map": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}

_TOKEN_TAG = re.compile(
    r'(<meta\s+name=["\']cyrrus-ui-token["\']\s+content=["\'])[^"\']*(["\']\s*/?>)',
    re.IGNORECASE,
)

_PLACEHOLDER = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="cyrrus-ui-token" content="{token}">
<title>Cyrrus dashboard</title>
</head>
<body>
<h1>Cyrrus dashboard</h1>
<p>The built dashboard has not been installed in this package yet.</p>
</body>
</html>
"""


def _is_loopback(host):
    return host in ("127.0.0.1", "::1", "localhost")


def ui_enabled(options, host):
    """Resolve the ``gateway.ui.enabled`` default for this binding."""
    ui = options.get("ui") if isinstance(options, dict) else None
    if isinstance(ui, dict) and "enabled" in ui:
        return bool(ui["enabled"])
    return bool(_is_loopback(host) or options.get("api_key_env"))


def inject_token(html, token):
    """Put the process token into the index.html meta tag exactly once."""
    text = html.decode("utf-8") if isinstance(html, bytes) else str(html)
    if _TOKEN_TAG.search(text):
        return _TOKEN_TAG.sub(lambda match: match.group(1) + token + match.group(2), text)
    tag = '<meta name="cyrrus-ui-token" content="%s">' % token
    if re.search(r"<head[^>]*>", text, re.IGNORECASE):
        return re.sub(r"(<head[^>]*>)", r"\1\n" + tag, text, count=1, flags=re.IGNORECASE)
    return tag + "\n" + text


class StaticSite:
    """Resolve and render files from a web root without escaping it."""

    def __init__(self, root=None):
        self.root = Path(root) if root is not None else Path(__file__).parent / "web"

    def _relative_path(self, url_path):
        route = urlsplit(url_path).path
        try:
            decoded = unquote(route)
        except Exception:  # noqa: BLE001 - malformed encodings are simply invalid paths
            raise DashboardError(400, "invalid_path", "The requested path is invalid.")
        decoded = decoded.replace("\\", "/")
        if "\x00" in decoded or decoded.startswith("//"):
            raise DashboardError(403, "invalid_path", "Path traversal is not allowed.")
        if re.match(r"^[A-Za-z]:", decoded.lstrip("/")):
            raise DashboardError(403, "invalid_path", "Absolute paths are not allowed.")
        relative = decoded[1:] if decoded.startswith("/") else decoded
        if relative == "ui":
            relative = ""
        elif relative.startswith("ui/"):
            relative = relative[3:]
        if relative.startswith("/") or ".." in relative.split("/"):
            raise DashboardError(403, "invalid_path", "Path traversal is not allowed.")
        parts = [part for part in relative.split("/") if part not in ("", ".")]
        if any(":" in part for part in parts):
            raise DashboardError(403, "invalid_path", "Absolute paths are not allowed.")
        return "/".join(parts)

    def _safe_file(self, relative):
        root = self.root.resolve()
        candidate = (root / relative).resolve() if relative else root / "index.html"
        try:
            resolved = candidate.resolve(strict=True)
            root_resolved = root.resolve(strict=True)
        except (OSError, RuntimeError):
            raise DashboardError(404, "file_not_found", "The static file does not exist.")
        try:
            if os.path.commonpath([str(root_resolved), str(resolved)]) != str(root_resolved):
                raise DashboardError(403, "invalid_path", "Path traversal is not allowed.")
        except ValueError:
            raise DashboardError(403, "invalid_path", "Path traversal is not allowed.")
        if not resolved.is_file():
            raise DashboardError(404, "file_not_found", "The static file does not exist.")
        return resolved

    def response(self, url_path, token, headers=None, head=False):
        """Return an :class:`ApiResponse` for a GET or HEAD static request."""
        headers = headers or {}
        relative = self._relative_path(url_path)
        is_index = not relative
        if not self.root.is_dir():
            # Frontend build folder may not exist yet.
            body = inject_token(_PLACEHOLDER, token).encode("utf-8")
            content_type = "text/html; charset=utf-8"
            modified = formatdate(0, usegmt=True)
        else:
            filename = self._safe_file(relative)
            raw = filename.read_bytes()
            body = inject_token(raw, token).encode("utf-8") if is_index else raw
            suffix = filename.suffix.lower()
            content_type = _MIME.get(suffix, "application/octet-stream")
            modified = formatdate(filename.stat().st_mtime, usegmt=True)
        etag = '"%s"' % hashlib.sha256(body).hexdigest()
        response_headers = dict(SECURITY_HEADERS)
        response_headers["Content-Type"] = content_type
        response_headers["ETag"] = etag
        response_headers["Last-Modified"] = modified
        response_headers["Cache-Control"] = "no-store"
        if headers.get("If-None-Match") == etag:
            return ApiResponse(304, headers=response_headers, body=b"")
        return ApiResponse(200, headers=response_headers, body=body)
