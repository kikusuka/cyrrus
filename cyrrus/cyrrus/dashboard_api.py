"""Dashboard JSON API and its request-security helpers.

Standard library only.  Every error raised from this module is a
:class:`DashboardError`, so the HTTP handler can render the one error shape
required by the dashboard contract.
"""
from __future__ import annotations

import hmac
import json
import secrets
from urllib.parse import urlsplit

JSON_CONTENT_TYPE = "application/json; charset=utf-8"
DASHBOARD_PREFIX = "/cyrrus/api/v1/"


class DashboardError(Exception):
    """An HTTP-visible dashboard error with a contract-shaped payload."""

    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class ApiResponse:
    """A response the gateway handler writes verbatim."""

    def __init__(self, status, payload=None, headers=None, body=None):
        self.status = status
        self.headers = dict(headers or {})
        if body is None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.headers.setdefault("Content-Type", JSON_CONTENT_TYPE)
        self.body = body
        self.headers.setdefault("Content-Length", str(len(self.body)))


def error_payload(code, message):
    return {"error": {"code": code, "message": message}}


def is_dashboard_path(path):
    route = urlsplit(path).path
    return (route == "/" or route.startswith("/ui/") or route == "/ui"
            or route.startswith(DASHBOARD_PREFIX))


def is_dashboard_api(path):
    return urlsplit(path).path.startswith(DASHBOARD_PREFIX)


def new_ui_token():
    """Per-process UI token; never persisted or logged."""
    return secrets.token_urlsafe(32)


def allowed_hosts(port, config):
    """Hosts accepted from the Host header for this gateway process."""
    hosts = {
        "127.0.0.1:%d" % port,
        "localhost:%d" % port,
        "[::1]:%d" % port,
    }
    options = config.get("gateway", {}) if isinstance(config, dict) else {}
    public = options.get("public_host") or options.get("host")
    if isinstance(public, str) and public.strip():
        public = public.strip().lower()
        hosts.add(public)
        if ":" not in public and not public.startswith("["):
            hosts.add("%s:%d" % (public, port))
    return hosts


def check_host(headers, port, config):
    """Reject DNS-rebinding Host headers before any dashboard work."""
    supplied = headers.get("Host")
    if not isinstance(supplied, str) or not supplied.strip():
        raise DashboardError(403, "invalid_host", "The Host header is missing.")
    host = supplied.strip().lower()
    if host not in allowed_hosts(port, config):
        raise DashboardError(403, "invalid_host",
                             "The Host header is not allowed for this gateway.")
    return host


def check_ui_token(headers, expected):
    """Constant-time check of the per-process X-Cyrrus-UI token."""
    supplied = headers.get("X-Cyrrus-UI")
    if not isinstance(supplied, str) or not supplied:
        raise DashboardError(403, "missing_ui_token",
                             "The X-Cyrrus-UI token is required.")
    if not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        raise DashboardError(403, "invalid_ui_token", "The X-Cyrrus-UI token is invalid.")


def check_origin(headers, port, config):
    """A non-GET request may only come from the dashboard page's own origin."""
    origin = headers.get("Origin")
    if not isinstance(origin, str) or not origin.strip():
        return
    origin = origin.strip().rstrip("/")
    allowed = {"http://" + host for host in allowed_hosts(port, config)}
    options = config.get("gateway", {}) if isinstance(config, dict) else {}
    public = options.get("public_host")
    if isinstance(public, str) and public.strip():
        public = public.strip().lower()
        allowed.add("https://" + public)
        if ":" not in public:
            allowed.add("https://%s:%d" % (public, port))
    if origin not in allowed:
        raise DashboardError(403, "invalid_origin",
                             "This origin may not call the dashboard API.")


def drain_body(rfile, length):
    """Read and discard a rejected body so the client can read our status."""
    remaining = length
    while remaining > 0:
        chunk = rfile.read(min(remaining, 65536))
        if not chunk:
            break
        remaining -= len(chunk)


def read_json_body(headers, rfile, max_body):
    """Read a bounded UTF-8 JSON body; malformed input is a clean 400/413."""
    raw_length = headers.get("Content-Length")
    if raw_length is None:
        return None
    try:
        length = int(raw_length)
    except (TypeError, ValueError):
        raise DashboardError(400, "invalid_length", "Content-Length is invalid.")
    if length < 0:
        raise DashboardError(400, "invalid_length", "Content-Length is invalid.")
    if length > max_body:
        drain_body(rfile, length)
        raise DashboardError(413, "body_too_large",
                             "The request body exceeds the configured limit.")
    data = rfile.read(length) if length else b""
    if len(data) != length:
        raise DashboardError(400, "incomplete_body", "The request body was incomplete.")
    if not data:
        return None
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise DashboardError(400, "invalid_json", "The request body is not valid UTF-8 JSON.")


def dispatch(gateway, method, path, query, payload, headers):
    """Route a validated dashboard request.  API endpoints are added by later items."""
    route = urlsplit(path).path
    if not is_dashboard_api(path):
        ui = gateway.options.get("ui")
        enabled = isinstance(ui, dict) and bool(ui.get("enabled", True))
        if not enabled:
            raise DashboardError(404, "ui_disabled", "The dashboard UI is disabled.")
        if method not in ("GET", "HEAD"):
            raise DashboardError(405, "method_not_allowed",
                                 "Static dashboard files are read-only.")
        # Imported here to avoid a module cycle: dashboard_static imports this module.
        from .dashboard_static import ui_enabled
        if not ui_enabled(gateway.options, gateway.options.get("host", "127.0.0.1")):
            raise DashboardError(404, "ui_disabled", "The dashboard UI is disabled.")
        site = getattr(gateway, "static_site", None)
        if site is None:
            raise DashboardError(404, "ui_disabled", "The dashboard UI is unavailable.")
        return site.response(path, gateway.ui_token, headers, head=(method == "HEAD"))
    raise DashboardError(404, "not_found", "No such dashboard endpoint.")
