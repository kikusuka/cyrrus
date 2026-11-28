"""Dashboard JSON API and its request-security helpers.

Standard library only.  Every error raised from this module is a
:class:`DashboardError`, so the HTTP handler can render the one error shape
required by the dashboard contract.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import secrets
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from . import tools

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


def _segments(path):
    tail = urlsplit(path).path[len(DASHBOARD_PREFIX):]
    return [unquote(part) for part in tail.split("/") if part]


def _params(query):
    return {key: values[-1] for key, values in
            parse_qs(query, keep_blank_values=True).items()}


def _int_param(params, name, default, minimum, maximum=None):
    raw = params.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise DashboardError(400, "invalid_query", "%s must be an integer." % name)
    if value < minimum or (maximum is not None and value > maximum):
        raise DashboardError(400, "invalid_query", "%s is out of range." % name)
    return value


def _flag_param(params, name):
    return str(params.get(name, "0")).lower() in ("1", "true", "yes", "on")


def _memory(gateway):
    memory = getattr(gateway.projector, "memory", None)
    if memory is None:
        raise DashboardError(500, "memory_error", "This gateway has no memory vault.")
    return memory


def _submit_memory(gateway, coroutine, failure_message):
    """Run a MemoryVault coroutine on the gateway's single loop.

    The SQLite backend uses asyncio locks, so a fresh loop in a dashboard
    thread could attach a Future to the wrong loop.  The backend already
    pushes its blocking SQL into asyncio.to_thread, so the event loop is not
    blocked by the read itself.
    """
    try:
        return gateway._submit(coroutine)
    except Exception:
        raise DashboardError(500, "memory_error", failure_message)


def _iso_utc(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso_epoch(epoch):
    if not epoch:
        return None
    return datetime.fromtimestamp(float(epoch), timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def _fact_item(fact):
    valid_at = fact.get("created") or fact.get("valid_at")
    return {
        "key": fact.get("key"),
        "value": fact.get("value"),
        "updated_at": valid_at,
        "valid_at": valid_at,
        "invalid_at": fact.get("invalid_at"),
    }


def _validate_session(session):
    try:
        tools.validate_session_id(session)
    except Exception:
        raise DashboardError(400, "invalid_session", "The session id is invalid.")


def _memory_facts(gateway, session, include_superseded=False):
    _validate_session(session)
    memory = _memory(gateway)
    facts = _submit_memory(
        gateway,
        memory.export_facts(session, include_superseded=include_superseded),
        "The session facts could not be read.",
    )
    return list(facts or [])


def _capabilities(gateway):
    memory = gateway.config.get("memory", {})
    return ApiResponse(200, {
        "version": "0.3.0",
        "features": {
            "trace": True,
            "hybrid": memory.get("retrieval") == "hybrid",
            "auth": bool(gateway.options.get("api_key_env")),
            "setup": True,
        },
    })


def _gateway_snapshot(gateway):
    """Non-async overview fields, offloaded from the event-loop path."""
    provider = gateway.config.get("provider", {})
    options = gateway.options
    port = getattr(gateway, "bound_port", options.get("port", 8787))
    return {
        "gateway": {
            "host": options.get("host", "127.0.0.1"),
            "port": port,
            "uptime_s": int(time.time() - gateway.started_at),
            "auth": bool(options.get("api_key_env")),
            "mode": options.get("mode", "inject"),
        },
        "tokens": gateway.token_snapshot(),
        "provider": {
            "service": provider.get("service"),
            "model": provider.get("model"),
            "configured": bool(provider.get("service") and
                               (provider.get("base_url") or provider.get("model"))),
        },
    }


def _overview(gateway):
    snapshot = gateway.run_dashboard(_gateway_snapshot, gateway)
    memory = _memory(gateway)
    sessions = _submit_memory(
        gateway, memory.list_sessions(), "The session list could not be read."
    )
    active = 0
    superseded = 0
    for session in sessions or []:
        session_id = session.get("id") or session.get("session_id")
        facts = _memory_facts(gateway, session_id, include_superseded=True)
        active += sum(1 for fact in facts if not fact.get("invalid_at"))
        superseded += sum(1 for fact in facts if fact.get("invalid_at"))
    snapshot["counts"] = {
        "sessions": len(sessions or []),
        "facts_active": active,
        "facts_superseded": superseded,
    }
    return ApiResponse(200, snapshot)


def _sessions(gateway):
    memory = _memory(gateway)
    sessions = _submit_memory(
        gateway, memory.list_sessions(), "The session list could not be read."
    )
    today = datetime.now(timezone.utc).date()
    items = []
    for session in sessions or []:
        session_id = session.get("id") or session.get("session_id")
        facts = _memory_facts(gateway, session_id)
        times = [parsed for parsed in (_iso_utc(fact.get("created")) for fact in facts) if parsed]
        activity = [0] * 30
        for value in times:
            day = datetime.fromisoformat(value.replace("Z", "+00:00")).date()
            age = (today - day).days
            if 0 <= age < 30:
                activity[29 - age] += 1
        items.append({
            "id": session_id,
            "facts_active": len(facts),
            "last_active": max(times) if times else None,
            "activity_30d": activity,
        })
    items.sort(key=lambda item: str(item["id"]))
    return ApiResponse(200, {"items": items})


def _facts(gateway, session, params):
    limit = _int_param(params, "limit", 50, 0, 200)
    offset = _int_param(params, "offset", 0, 0)
    include_superseded = _flag_param(params, "include_superseded")
    facts = _memory_facts(gateway, session, include_superseded)
    query = params.get("q")
    if query is not None and query.strip():
        memory = _memory(gateway)

        async def search():
            await memory._ensure_initialized()
            ranked, _dropped = await memory._backend.retrieve_ranked(
                session, query, limit=200, score_threshold=0.0,
                max_df_fraction=memory.max_df_fraction, remove_stopwords=True,
            )
            return [row[1] for row in ranked]

        keys = set(_submit_memory(gateway, search(), "The fact search failed."))
        facts = [fact for fact in facts if fact.get("key") in keys]
    total = len(facts)
    items = [_fact_item(fact) for fact in facts[offset:offset + limit]]
    return ApiResponse(200, {"total": total, "items": items})


def _history(gateway, session, params):
    key = params.get("key")
    if not key:
        raise DashboardError(400, "invalid_query", "The key query parameter is required.")
    _validate_session(session)
    try:
        tools.validate_keyword(key)
    except Exception:
        raise DashboardError(400, "invalid_key", "The fact key is invalid.")
    memory = _memory(gateway)
    versions = _submit_memory(
        gateway, memory.get_fact_history(session, key),
        "The fact history could not be read.",
    )
    return ApiResponse(200, {
        "key": key,
        "versions": [
            {
                "value": version.get("value"),
                "valid_at": version.get("valid_at"),
                "invalid_at": version.get("invalid_at"),
            }
            for version in versions
        ],
    })


def _trace_last(gateway):
    with gateway.lock:
        latest = gateway.traces[-1] if gateway.traces else None
    if latest is None:
        return ApiResponse(200, {"available": False, "reason": "no_requests_yet"})
    values_hidden = not bool(gateway.config.get("memory", {}).get("trace_values", False))
    candidates = []
    for index, candidate in enumerate(latest.get("candidates") or [], 1):
        included = bool(candidate.get("included"))
        if included:
            reason = "top_score" if index == 1 else (candidate.get("reason") or "included")
        else:
            reason = candidate.get("dropped_reason") or candidate.get("reason") or "dropped"
        candidates.append({
            "rank": index,
            "key": candidate.get("key") or candidate.get("id"),
            "value": None if values_hidden else candidate.get("value"),
            "score": float(candidate.get("score") or 0.0),
            "included": included,
            "reason": reason,
        })
    return ApiResponse(200, {
        "available": True,
        "session": latest.get("session"),
        "at": _iso_epoch(latest.get("_at")) or _iso_epoch(time.time()),
        "injected_tokens": int(latest.get("_injected_tokens") or 0),
        "values_hidden": values_hidden,
        "candidates": candidates,
    })


def _settings_get(gateway):
    memory = gateway.config.get("memory", {})
    provider = gateway.config.get("provider", {})
    options = gateway.options
    env_name = provider.get("api_key_env") or "CYRRUS_PROVIDER_API_KEY"
    secret_set = bool(gateway._secret(env_name))
    return ApiResponse(200, {
        "memory": {
            "min_relative_score": memory.get("min_relative_score", 0.5),
            "max_df_fraction": memory.get("max_df_fraction", 0.5),
            "trace_values": bool(memory.get("trace_values", False)),
            "retrieval": "hybrid" if memory.get("retrieval") == "hybrid" else "bm25",
        },
        "provider": {
            "service": provider.get("service"),
            "base_url": provider.get("base_url"),
            "model": provider.get("model"),
            "api_key": {"set": secret_set},
        },
        "gateway": {
            "mode": options.get("mode", "inject"),
            "session": options.get("session", "default"),
        },
    })


def dispatch(gateway, method, path, query, payload, headers):
    """Route a validated dashboard request.  Write endpoints arrive in item 4."""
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

    parts = _segments(path)
    if method != "GET":
        raise DashboardError(405, "method_not_allowed", "This endpoint is read-only.")
    if parts == ["capabilities"]:
        return _capabilities(gateway)
    if parts == ["overview"]:
        return _overview(gateway)
    if parts == ["sessions"]:
        return _sessions(gateway)
    if len(parts) == 3 and parts[0] == "sessions" and parts[2] == "facts":
        return _facts(gateway, parts[1], _params(query))
    if len(parts) == 3 and parts[0] == "sessions" and parts[2] == "history":
        return _history(gateway, parts[1], _params(query))
    if parts == ["trace", "last"]:
        return _trace_last(gateway)
    if parts == ["settings"]:
        return _settings_get(gateway)
    raise DashboardError(404, "not_found", "No such dashboard endpoint.")
