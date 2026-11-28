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
               {"rank":2,"key":"friend_city","value":null,"score":1.1,"included":false,"reason":"below_relative_floor"}]}
```
`{"available":false,"reason":"no_requests_yet"}` when there is nothing. `value` is null
unless `memory.trace_values` is true. Prompt text is never included.

`GET /cyrrus/api/v1/settings` ->
```
{"memory":{"min_relative_score":0.5,"max_df_fraction":0.5,"trace_values":false,"retrieval":"bm25"},
 "provider":{"service":"ollama","base_url":"http://127.0.0.1:11434/v1","model":"llama3.1","api_key":{"set":false}},
 "gateway":{"mode":"inject","session":"default"}}
```
`PUT /cyrrus/api/v1/settings` with any subset of the above (except secrets) ->
`{"saved":true,"restart_required":false}`; invalid values: 422 with the error object
(use the existing config validation). `provider.api_key` may be sent write-only as a string.

`GET /cyrrus/api/v1/setup/status` ->
`{"onboarded":false,"detected":[{"service":"ollama","base_url":"http://127.0.0.1:11434/v1","models":["llama3.1"]}],"provider":{"configured":false}}`

`POST /cyrrus/api/v1/setup` body `{"service":"ollama","base_url":"...","model":"llama3.1","api_key":"optional"}` ->
`{"saved":true,"gateway_url":"http://127.0.0.1:8787/v1"}` (the key goes to `.env`, never to the config file).
