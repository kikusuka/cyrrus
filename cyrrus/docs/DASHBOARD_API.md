# Cyrrus dashboard: API contract (v1)

The dashboard is a static web page served by the gateway itself (same host and
port), plus a small JSON API. Standard library only on the server. Everything
below is the CONTRACT: the frontend builds against it with a mock, the backend
implements it. Neither side may add or change a field without a written
proposal in CONTRACT_CHANGES.md.

## Serving
- `GET /` and `GET /ui/*` serve static files from the package folder
  `cyrrus/web/` (index.html, app.js, style.css, assets). No CDN, no external
  requests. Responses carry `Content-Security-Policy: default-src 'self'`,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
- JSON API under `/cyrrus/api/v1/`. JSON only, UTF-8.
- Config switch `gateway.ui.enabled` (default true when the gateway is bound to
  loopback; default false when bound elsewhere unless `gateway.api_key_env` is set).

## Security rules (server side, all tested)
1. `Host` header must be `127.0.0.1:<port>` or `localhost:<port>` (or the
   configured public host); anything else gets 403 (DNS rebinding).
2. Every non-GET request must carry `X-Cyrrus-UI: <token>`. The token is random
   per process start and is delivered inside index.html as
   `<meta name="cyrrus-ui-token" content="...">`. Missing or wrong: 403.
3. Non-GET requests with an `Origin` header that does not match the page's own
   origin: 403.
4. When `gateway.api_key_env` is set, every API route needs
   `Authorization: Bearer <key>` (constant-time check, already implemented);
   static files and /health stay open. The UI shows an "access key" screen on 401.
5. Secrets are never returned: API keys appear only as `{"set": true|false}`.
6. No CORS headers are ever sent.

## Errors
Status 4xx/5xx with body `{"error": {"code": "<snake_case>", "message": "<human text>"}}`.

## Endpoints
`GET /cyrrus/api/v1/capabilities` ->
`{"version":"0.3.0","features":{"trace":true,"hybrid":false,"auth":false,"setup":true}}`

`GET /cyrrus/api/v1/overview` ->
```
{"gateway":{"host":"127.0.0.1","port":8787,"uptime_s":1234,"auth":false,"mode":"inject"},
 "counts":{"sessions":3,"facts_active":22,"facts_superseded":4},
 "tokens":{"last_turn_injected":41,"avg_injected_per_turn":38.5,"turns_seen":120},
 "provider":{"service":"ollama","model":"llama3.1","configured":true}}
```
`GET /cyrrus/api/v1/sessions` ->
`{"items":[{"id":"work","facts_active":12,"last_active":"2026-11-20T09:14:00Z","activity_30d":[0,0,3,1, ... 30 ints]}]}`

`GET /cyrrus/api/v1/sessions/{id}/facts?q=&limit=50&offset=0&include_superseded=0` ->
`{"total":12,"items":[{"key":"user_location","value":"Porto","updated_at":"...","valid_at":"...","invalid_at":null}]}`
(limit max 200)

`POST /cyrrus/api/v1/sessions/{id}/facts` body `{"key":"user_pet","value":"cat named Miso"}` -> 201 with the created item.
`DELETE /cyrrus/api/v1/sessions/{id}/facts/{key}` -> 204.
`DELETE /cyrrus/api/v1/sessions/{id}` -> 204 (forget whole session).
`GET /cyrrus/api/v1/sessions/{id}/export` -> JSON file download (same format as the CLI export).

`GET /cyrrus/api/v1/sessions/{id}/history?key=user_location` ->
`{"key":"user_location","versions":[{"value":"Lisbon","valid_at":"...","invalid_at":"..."},{"value":"Porto","valid_at":"...","invalid_at":null}]}`

`GET /cyrrus/api/v1/trace/last` ->
```
{"available":true,"session":"work","at":"2026-11-20T09:14:02Z","injected_tokens":41,
 "values_hidden":true,
 "candidates":[{"rank":1,"key":"user_location","value":null,"score":3.12,"included":true,"reason":"top_score"},
               {"rank":2,"key":"friend_city","value":null,"score":1.1,"included":false,"reason":"below_relative_floor"}],
 "knowledge":[{"slide_id":"doc_7","source":"/docs/runbook.md","chunk_index":0,"score":4.2}]}
```
`{"available":false,"reason":"no_requests_yet"}` when there is nothing. `value` is null
unless `memory.trace_values` is true. Prompt text is never included.

Every candidate `reason` is one of this closed set:

- `top_score` — the highest-ranked included candidate.
- `included` — included by retrieval.
- `pinned` — included because the fact is pinned.
- `profile` — included by the profile channel (M3.3): a stable identity fact
  sent every turn regardless of query overlap. Proposal:
  `docs/prompts/M3.3-profile-contract.md`.
- `below_relative_floor` — dropped below the top-score-relative floor.
- `below_threshold` — dropped below the retrieval threshold.
- `below_limit` — dropped by the per-request fact limit.
- `dropped_from_tray_over_budget` — dropped to stay within the token budget,
  including tray eviction.
- `over_fact_cap` — dropped by the per-turn fact cap.
- `ghost_expired` — a ghost slide aged out of the tray.
- `other` — any engine-private or unrecognised value. Internal strings are
  never copied into the response; unknown ones map to `other`.

`GET /cyrrus/api/v1/settings` ->
```
{"memory":{"min_relative_score":0.5,"max_df_fraction":0.5,"trace_values":false,"retrieval":"bm25","profile_keys":null},
 "provider":{"service":"ollama","base_url":"http://127.0.0.1:11434/v1","model":"llama3.1","api_key":{"set":false}},
 "gateway":{"mode":"inject","session":"default"}}
```
`PUT /cyrrus/api/v1/settings` with any subset of the above (except secrets) ->
`{"saved":true,"restart_required":false}`; invalid values: 422 with the error object
(use the existing config validation). `provider.api_key` may be sent write-only as a string.
`memory.profile_keys` is a list of fact keys for the profile channel (M3.3),
`null` for the built-in defaults, or `[]` to disable it; changes apply live.

`GET /cyrrus/api/v1/knowledge/sources` ->
`{"sources":[{"path":"/docs/handbook.txt","kind":"text","size":2048,"mtime":...,"ingested_at":...,"chunks":4}]}`

`POST /cyrrus/api/v1/knowledge/sources` body `{"path":"/docs or file.md"}` ->
`{"ok":true,"sources":1,"chunks":12,"skipped":[...],"unchanged":[...]}` — ingests a
file or folder (text/markdown built in; PDF needs the optional `pypdf`). Files whose
size+mtime are unchanged are reported under `unchanged`, not re-chunked.

`DELETE /cyrrus/api/v1/knowledge/sources` body `{"path":"..."}` ->
`{"ok":true,"removed":true}` — removes the source and its chunks; files on disk are untouched.

`GET /cyrrus/api/v1/knowledge/search?q=rollback` ->
`{"hits":[{"slide_id":"doc_7","source":"...","source_name":"runbook.md","chunk_index":0,"score":4.2,"tokens":64,"excerpt":"..."}]}`
— the same BM25 ranking the projector uses; excerpts are truncated to 500 chars.

All four return 404 `knowledge_disabled` when `knowledge.enabled` is false.
Document chunks are untrusted data: they are injected into prompts inside an
explicit "untrusted reference data" block, capped by `knowledge.max_tokens`
(default 500, separate from the fact budget) and `knowledge.max_chunks`
(default 3), and never fed to the fact extractor. Chunk text is only sent to
the model endpoint when injected — the same trust level as facts.

`GET /cyrrus/api/v1/setup/status` ->
`{"onboarded":false,"detected":[{"service":"ollama","base_url":"http://127.0.0.1:11434/v1","models":["llama3.1"]}],"provider":{"configured":false}}`

`POST /cyrrus/api/v1/setup` body `{"service":"ollama","base_url":"...","model":"llama3.1","api_key":"optional"}` ->
`{"saved":true,"gateway_url":"http://127.0.0.1:8787/v1"}` (the key goes to `.env`, never to the config file).

## Curl examples

Every command below was run verbatim against a live gateway on `127.0.0.1:8787`
(py3.9, no numpy). The last line of each response is the HTTP status printed by
`-w '\n%{http_code}'`; ports and timestamps are from that run. Read-only routes
need no UI token; every write route does.

Get the per-process UI token from the served page (it is never persisted):

```
TOKEN=$(curl -s http://127.0.0.1:8787/ | sed -n 's/.*name="cyrrus-ui-token" content="\([^"]*\)".*/\1/p')
export UI_TOKEN="$TOKEN"
```

Read-only:

```
curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/capabilities
{"version": "0.3.0", "features": {"trace": true, "hybrid": false, "auth": false, "setup": true}}
200

curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/overview
{"gateway": {"host": "127.0.0.1", "port": 8787, "uptime_s": 0, "auth": false, "mode": "inject"}, "tokens": {"last_turn_injected": 0, "avg_injected_per_turn": 0.0, "turns_seen": 0}, "provider": {"service": "ollama", "model": "test-model", "configured": true}, "counts": {"sessions": 1, "facts_active": 2, "facts_superseded": 2}}
200

curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/sessions
{"items": [{"id": "work", "facts_active": 2, "last_active": "2026-11-28T16:18:11Z", "activity_30d": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2]}]}
200

curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/sessions/work/facts?limit=2
{"total": 2, "items": [{"key": "user_location", "value": "Lisbon", "updated_at": "2026-11-28T16:18:11.183114", "valid_at": "2026-11-28T16:18:11.183114", "invalid_at": null}, {"key": "friend_city", "value": "Berlin", "updated_at": "2026-11-28T16:18:11.215113", "valid_at": "2026-11-28T16:18:11.215113", "invalid_at": null}]}
200

curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/sessions/work/history?key=user_location
{"key": "user_location", "versions": [{"value": "Lisbon", "valid_at": "2026-11-28T16:17:48.557031", "invalid_at": "2026-11-28T16:18:11.183114"}, {"value": "Lisbon", "valid_at": "2026-11-28T16:18:11.183114", "invalid_at": null}]}
200

curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/sessions/work/export
[
  {
    "key": "user_location",
    "value": "Lisbon",
    "created": "2026-11-28T16:18:11.183114",
    "invalid_at": null
  },
  {
    "key": "friend_city",
    "value": "Berlin",
    "created": "2026-11-28T16:18:11.215113",
    "invalid_at": null
  }
]
200

curl -sS -w '\n%{http_code}' -H 'Content-Type: application/json' -d '{"model":"test-model","messages":[{"role":"user","content":"user location Lisbon"}],"user":"work"}' http://127.0.0.1:8787/v1/chat/completions
{"choices":[{"message":{"content":"Documented example response."}}]}
200

curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/trace/last
{"available": true, "session": "work", "at": "2026-11-28T10:48:12Z", "injected_tokens": 7, "values_hidden": true, "candidates": [{"rank": 1, "key": "user_location", "value": null, "score": 1.6105014218021507, "included": true, "reason": "top_score"}]}
200

curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/settings
{"memory": {"min_relative_score": 0.5, "max_df_fraction": 0.5, "trace_values": false, "retrieval": "bm25", "profile_keys": null}, "provider": {"service": "ollama", "base_url": "http://127.0.0.1:17449/v1", "model": "test-model", "api_key": {"set": false}}, "gateway": {"mode": "inject", "session": "default"}}
200

curl -sS -w '\n%{http_code}' http://127.0.0.1:8787/cyrrus/api/v1/setup/status
{"onboarded": false, "detected": [{"service": "ollama", "base_url": "http://localhost:11434", "models": ["qwen2.5-coder:0.5b"]}], "provider": {"configured": true}}
200
```

Writes (UI token required):

```
curl -sS -w '\n%{http_code}' -X PUT -H 'X-Cyrrus-UI: $UI_TOKEN' -H 'Content-Type: application/json' -d '{"memory":{"trace_values":true}}' http://127.0.0.1:8787/cyrrus/api/v1/settings
{"saved": true, "restart_required": false}
200

curl -sS -w '\n%{http_code}' -X POST -H 'X-Cyrrus-UI: $UI_TOKEN' -H 'Content-Type: application/json' -d '{"service":"ollama","base_url":"http://127.0.0.1:11434/v1","model":"llama3.1"}' http://127.0.0.1:8787/cyrrus/api/v1/setup
{"saved": true, "gateway_url": "http://127.0.0.1:8787/v1"}
200

curl -sS -w '\n%{http_code}' -X POST -H 'X-Cyrrus-UI: $UI_TOKEN' -H 'Content-Type: application/json' -d '{"key":"user_pet","value":"cat named Miso"}' http://127.0.0.1:8787/cyrrus/api/v1/sessions/work/facts
{"key": "user_pet", "value": "cat named Miso", "updated_at": "2026-11-28T16:18:15.114695", "valid_at": "2026-11-28T16:18:15.114695", "invalid_at": null}
201

curl -sS -w '\n%{http_code}' -X DELETE -H 'X-Cyrrus-UI: $UI_TOKEN' http://127.0.0.1:8787/cyrrus/api/v1/sessions/work/facts/friend_city
204

curl -sS -w '\n%{http_code}' -X DELETE -H 'X-Cyrrus-UI: $UI_TOKEN' http://127.0.0.1:8787/cyrrus/api/v1/sessions/work
204
```
