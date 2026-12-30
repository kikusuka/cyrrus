"""Dashboard JSON API and its request-security helpers.

Standard library only.  Every error raised from this module is a
:class:`DashboardError`, so the HTTP handler can render the one error shape
required by the dashboard contract.
"""
from __future__ import annotations

import asyncio
import copy
import hmac
import json
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import services, tools
from .config import (
    get_user_dotenv_path,
    save_config_file,
    save_user_config,
    update_dotenv,
    validate_config,
)

JSON_CONTENT_TYPE = "application/json; charset=utf-8"
DASHBOARD_PREFIX = "/cyrrus/api/v1/"

# The dashboard contract exposes a closed set of trace reasons.  Internal
# retrievers use a few human-readable spellings, so normalise them here and
# never leak an engine-private string to the UI.
TRACE_REASONS = frozenset({
    "top_score",
    "included",
    "pinned",
    "profile",
    "below_relative_floor",
    "below_threshold",
    "below_limit",
    "dropped_from_tray_over_budget",
    "over_fact_cap",
    "ghost_expired",
    "expired",
    "other",
})
_TRACE_REASON_ALIASES = {
    "included": "included",
    "pinned": "pinned",
    "profile": "profile",
    "top_score": "top_score",
    "below_relative_floor": "below_relative_floor",
    "below_threshold": "below_threshold",
    "below threshold": "below_threshold",
    "below_limit": "below_limit",
    "dropped_from_tray_over_budget": "dropped_from_tray_over_budget",
    "over token budget": "dropped_from_tray_over_budget",
    "over_token_budget": "dropped_from_tray_over_budget",
    "over_fact_cap": "over_fact_cap",
    "over fact cap": "over_fact_cap",
    "ghost_expired": "ghost_expired",
    "ghost expired": "ghost_expired",
    "expired": "expired",
}


def trace_reason(value, default="other"):
    """Return a contract reason, mapping engine-private values to ``other``."""
    if not isinstance(value, str):
        return default
    return _TRACE_REASON_ALIASES.get(value.strip().lower(), "other")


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
        mapped = trace_reason(
            candidate.get("reason") if included
            else (candidate.get("dropped_reason") or candidate.get("reason")),
            default="included" if included else "other",
        )
        if included:
            # top_score labels only a plain retrieval hit; pinned/profile
            # facts keep their own reason even at rank 1.
            reason = "top_score" if index == 1 and mapped == "included" else mapped
        else:
            reason = mapped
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
        # M4.1: document chunks injected this turn, with their source
        # citations. Paths are the user's own local files; no chunk text.
        "knowledge": latest.get("knowledge_citations") or [],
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
            "profile_keys": memory.get("profile_keys"),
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


def _require_object(payload, code="invalid_body"):
    if not isinstance(payload, dict):
        raise DashboardError(400, code, "The request body must be a JSON object.")
    return payload


def _apply_config(gateway, validated):
    """Replace the live config in place so every handler sees the new values."""
    gateway.config.clear()
    gateway.config.update(validated)
    gateway.options = gateway.config["gateway"]
    projector = getattr(gateway, "projector", None)
    memory = getattr(projector, "memory", None)
    settings = validated.get("memory", {})
    for name in ("trace_values", "min_relative_score", "max_df_fraction",
                 "profile_keys"):
        if name in settings and hasattr(memory, name):
            setattr(memory, name, settings[name])
    # The projector decides whether a *new* trace carries values; the memory
    # vault alone cannot make that decision for the next turn.
    if "trace_values" in settings and hasattr(projector, "trace_values"):
        projector.trace_values = bool(settings["trace_values"])


def _persist_config(validated, api_key=None, env_name=None, config_dir=None):
    """Save the per-user config; the key itself only ever reaches .env.

    The installed app's working directory is arbitrary, so both files must
    live in the user config directory that ``load_config`` reads at startup.
    The desktop app passes its own directory, so it wins over the global one.
    """
    try:
        if config_dir is not None:
            save_config_file(validated, Path(config_dir) / "cyrrus.config.json")
        else:
            save_user_config(validated)
        if api_key is not None:
            env_path = Path(config_dir) / ".env" if config_dir is not None else get_user_dotenv_path()
            update_dotenv(env_name, api_key, path=env_path)
    except OSError as exc:
        raise DashboardError(500, "save_failed", "The configuration could not be saved: %s" % exc)


def _post_fact(gateway, session, payload):
    _validate_session(session)
    body = _require_object(payload)
    if "key" not in body or "value" not in body:
        raise DashboardError(400, "invalid_body", "Both key and value are required.")
    key = body["key"]
    value = body["value"]
    if not isinstance(key, str) or not key.strip() or len(key) > tools.MAX_KEYWORD_LENGTH:
        raise DashboardError(400, "invalid_key", "The fact key is invalid.")
    if not isinstance(value, str) or len(value) > tools.MAX_FACT_VALUE_LENGTH:
        raise DashboardError(400, "invalid_value", "The fact value is invalid.")
    try:
        tools.validate_keyword(key)
    except ValueError:
        raise DashboardError(400, "invalid_key", "The fact key is invalid.")
    _submit_memory(
        gateway,
        _memory(gateway).upsert(session, key, value, max(1, len(value.split()))),
        "The fact could not be saved.",
    )
    saved = [fact for fact in _memory_facts(gateway, session) if fact.get("key") == key]
    item = _fact_item(saved[-1]) if saved else {
        "key": key, "value": value, "updated_at": None,
        "valid_at": None, "invalid_at": None,
    }
    return ApiResponse(201, item)


def _delete_fact(gateway, session, key):
    _validate_session(session)
    if not isinstance(key, str) or not key.strip():
        raise DashboardError(400, "invalid_key", "The fact key is invalid.")
    try:
        tools.validate_keyword(key)
    except ValueError:
        raise DashboardError(400, "invalid_key", "The fact key is invalid.")
    _submit_memory(
        gateway, _memory(gateway).forget_fact(session, key),
        "The fact could not be deleted.",
    )
    return ApiResponse(204, body=b"")


def _delete_session(gateway, session):
    _validate_session(session)
    _submit_memory(
        gateway, _memory(gateway).forget_session(session),
        "The session could not be deleted.",
    )
    return ApiResponse(204, body=b"")


def _export(gateway, session):
    _validate_session(session)
    facts = _memory_facts(gateway, session)
    filename = re.sub(r"[^A-Za-z0-9_.-]+", "_", session).strip("._") or "session"
    headers = {
        "Content-Type": JSON_CONTENT_TYPE,
        "Content-Disposition": 'attachment; filename="%s.json"' % filename,
        "Cache-Control": "no-store",
    }
    body = json.dumps(facts, ensure_ascii=False, indent=2).encode("utf-8")
    return ApiResponse(200, headers=headers, body=body)


_SETTING_FIELDS = {
    "memory": ("min_relative_score", "max_df_fraction", "trace_values",
               "retrieval", "profile_keys"),
    "provider": ("service", "base_url", "model", "api_key"),
    "gateway": ("mode", "session"),
}


def _settings_put(gateway, payload):
    if not isinstance(payload, dict):
        raise DashboardError(422, "invalid_settings", "Settings must be a JSON object.")
    for section, values in payload.items():
        allowed = _SETTING_FIELDS.get(section)
        if allowed is None or not isinstance(values, dict):
            raise DashboardError(422, "invalid_settings",
                                 "Unknown settings section: %s" % section)
        for name, value in values.items():
            if name not in allowed:
                raise DashboardError(422, "invalid_settings",
                                     "Unknown setting: %s.%s" % (section, name))
            if section == "provider" and name == "api_key" and not isinstance(value, str):
                raise DashboardError(422, "invalid_settings",
                                     "provider.api_key must be a string.")

    # One snapshot, one validate, one save, one live apply — all under the
    # gateway's config lock, so two concurrent writers cannot both start from
    # the same pre-update copy and lose each other's fields.
    with gateway._config_lock:
        candidate = copy.deepcopy(gateway.config)
        api_key = None
        for section, values in payload.items():
            for name, value in values.items():
                if section == "provider" and name == "api_key":
                    api_key = value
                    continue
                if section == "memory" and name == "retrieval" and value == "bm25":
                    value = "keyword"
                candidate.setdefault(section, {})[name] = value

        env_name = None
        if api_key is not None:
            provider = candidate.get("provider", {})
            env_name = provider.get("api_key_env")
            if not env_name:
                known = services.get_service(provider.get("service"))
                env_name = getattr(known, "api_key_env_var", None) or "CYRRUS_PROVIDER_API_KEY"
            provider["api_key_env"] = env_name

        try:
            validated = validate_config(candidate)
        except (TypeError, ValueError) as exc:
            raise DashboardError(422, "invalid_settings", str(exc))
        _persist_config(
            validated,
            api_key=api_key,
            env_name=env_name,
            config_dir=getattr(gateway, "config_dir", None),
        )
        _apply_config(gateway, validated)
        if api_key is not None:
            gateway.reload_dotenv()
            gateway.dotenv[env_name] = api_key
    return ApiResponse(200, {"saved": True, "restart_required": False})


def _setup_probe():
    """Detect local providers and their models (always run off the event loop)."""
    detected = []
    try:
        reachable = tools.detect_services(timeout=0.25)
    except Exception:  # noqa: BLE001 - discovery is best effort
        return detected
    for service_id, is_up in (reachable or {}).items():
        if not is_up:
            continue
        service = services.get_service(service_id)
        if service is None:
            continue
        models = []
        result = tools.list_models(service_id, base_url=service.default_base_url, timeout=1.0)
        if result.get("success"):
            models = result.get("models") or []
        detected.append({
            "service": service_id,
            "base_url": service.default_base_url,
            "models": models,
        })
    return detected


def _setup_status(gateway):
    detected = gateway.run_dashboard(_setup_probe)
    provider = gateway.config.get("provider", {})
    return ApiResponse(200, {
        "onboarded": bool(gateway.config.get("ui", {}).get("onboarded", False)),
        "detected": detected,
        "provider": {"configured": bool(provider.get("service") and provider.get("model"))},
    })


def _setup_post(gateway, payload):
    body = _require_object(payload)
    service_id = body.get("service")
    if not isinstance(service_id, str) or not service_id.strip():
        raise DashboardError(400, "invalid_service", "A known service is required.")
    service = services.get_service(service_id)
    if service is None:
        raise DashboardError(400, "invalid_service", "A known service is required.")
    model = body.get("model")
    if not isinstance(model, str) or not model.strip():
        raise DashboardError(400, "invalid_setup", "A model is required.")
    base_url = body.get("base_url") or service.default_base_url
    if not isinstance(base_url, str) or not base_url.strip():
        raise DashboardError(400, "invalid_setup", "The base URL is invalid.")
    api_key = body.get("api_key")
    if api_key is not None and not isinstance(api_key, str):
        raise DashboardError(400, "invalid_setup", "The API key must be a string.")

    # Setup writes the same config as PUT /settings: share the lock so the two
    # endpoints cannot interleave a stale snapshot over each other.
    with gateway._config_lock:
        candidate = copy.deepcopy(gateway.config)
        provider = candidate.setdefault("provider", {})
        env_name = provider.get("api_key_env") or service.api_key_env_var
        if api_key:
            env_name = env_name or "CYRRUS_PROVIDER_API_KEY"
        candidate["provider"] = {
            "service": service_id,
            "base_url": base_url,
            "model": model,
            "api_key_env": env_name,
        }
        candidate.setdefault("ui", {})["onboarded"] = True
        try:
            validated = validate_config(candidate)
        except (TypeError, ValueError) as exc:
            raise DashboardError(400, "invalid_setup", str(exc))
        _persist_config(
            validated,
            api_key=api_key or None,
            env_name=env_name,
            config_dir=getattr(gateway, "config_dir", None),
        )
        _apply_config(gateway, validated)
        if api_key:
            gateway.reload_dotenv()
            gateway.dotenv[env_name] = api_key

    host = gateway.options.get("host", "127.0.0.1")
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1"
    port = getattr(gateway, "bound_port", gateway.options.get("port", 8787))
    return ApiResponse(200, {
        "saved": True,
        "gateway_url": "http://%s:%d/v1" % (host, port),
    })


def _method_error():
    raise DashboardError(405, "method_not_allowed", "This method is not allowed here.")


def _knowledge(gateway):
    """The gateway's KnowledgeBase, or 404 when the channel is disabled."""
    projector = getattr(gateway, "projector", None)
    kb = getattr(projector, "knowledge", None) if projector is not None else None
    if kb is None:
        raise DashboardError(
            404, "knowledge_disabled", "Document knowledge is disabled."
        )
    return kb


def _knowledge_sources(gateway):
    return ApiResponse(200, {"sources": _knowledge(gateway).list_sources()})


def _knowledge_ingest(gateway, payload):
    _require_object(payload)
    path = payload.get("path")
    if not isinstance(path, str) or not path.strip():
        raise DashboardError(
            400, "invalid_body", "payload.path must be a non-empty string."
        )
    try:
        result = _knowledge(gateway).ingest(path.strip())
    except FileNotFoundError as exc:
        raise DashboardError(404, "not_found", str(exc))
    return ApiResponse(200, {"ok": True, **result})


def _knowledge_remove(gateway, payload):
    _require_object(payload)
    path = payload.get("path")
    if not isinstance(path, str) or not path.strip():
        raise DashboardError(
            400, "invalid_body", "payload.path must be a non-empty string."
        )
    removed = _knowledge(gateway).remove(path.strip())
    return ApiResponse(200, {"ok": True, "removed": removed})


def _knowledge_search(gateway, params):
    query = params.get("q", "")
    if not isinstance(query, str) or not query.strip():
        raise DashboardError(
            400, "invalid_query", "q must be a non-empty string."
        )
    hits = _knowledge(gateway).search(query.strip())
    return ApiResponse(200, {
        "hits": [
            {
                "slide_id": h.slide_id,
                "source": h.source_path,
                "source_name": h.source_name,
                "chunk_index": h.chunk_index,
                "score": round(h.score, 4),
                "tokens": h.tokens,
                "excerpt": h.text[:500],
            }
            for h in hits
        ]
    })


def dispatch(gateway, method, path, query, payload, headers):
    """Route a validated dashboard request to a read, write or static handler."""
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
    if parts == ["capabilities"]:
        if method != "GET": _method_error()
        return _capabilities(gateway)
    if parts == ["overview"]:
        if method != "GET": _method_error()
        return _overview(gateway)
    if parts == ["sessions"]:
        if method != "GET": _method_error()
        return _sessions(gateway)
    if parts == ["trace", "last"]:
        if method != "GET": _method_error()
        return _trace_last(gateway)
    if parts == ["settings"]:
        if method == "GET":
            return _settings_get(gateway)
        if method == "PUT":
            return _settings_put(gateway, payload)
        _method_error()
    if parts == ["setup", "status"]:
        if method != "GET": _method_error()
        return _setup_status(gateway)
    if parts == ["setup"]:
        if method == "POST":
            return _setup_post(gateway, payload)
        _method_error()
    if len(parts) == 2 and parts[0] == "sessions":
        if method != "DELETE": _method_error()
        return _delete_session(gateway, parts[1])
    if len(parts) == 3 and parts[0] == "sessions" and parts[2] == "facts":
        if method == "GET":
            return _facts(gateway, parts[1], _params(query))
        if method == "POST":
            return _post_fact(gateway, parts[1], payload)
        _method_error()
    if len(parts) == 3 and parts[0] == "sessions" and parts[2] == "export":
        if method != "GET": _method_error()
        return _export(gateway, parts[1])
    if len(parts) == 3 and parts[0] == "sessions" and parts[2] == "history":
        if method != "GET": _method_error()
        return _history(gateway, parts[1], _params(query))
    if len(parts) == 4 and parts[0] == "sessions" and parts[2] == "facts":
        if method != "DELETE": _method_error()
        return _delete_fact(gateway, parts[1], parts[3])
    if parts == ["knowledge", "sources"]:
        if method == "GET":
            return _knowledge_sources(gateway)
        if method == "POST":
            return _knowledge_ingest(gateway, payload)
        if method == "DELETE":
            return _knowledge_remove(gateway, payload)
        _method_error()
    if parts == ["knowledge", "search"]:
        if method != "GET": _method_error()
        return _knowledge_search(gateway, _params(query))
    raise DashboardError(404, "not_found", "No such dashboard endpoint.")
