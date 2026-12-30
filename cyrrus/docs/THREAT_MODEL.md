# Threat model (M5.2)

Scope: the Cyrrus gateway, dashboard API/UI, plugin loading, document
ingestion (M4.1), secrets handling, and installers. This is an engineering
review, not an audit — it names what we protect, what we assume, and the
residual risks we accept knowingly.

## Assets

- **Memories** — per-session facts (personal data by definition).
- **Document chunks** — whatever the user ingests (M4.1).
- **Provider credentials** — upstream API keys.
- **The gateway port** — anything reachable on it can spend the user's
  model quota and read injected context.
- **Integrity of prompts** — facts/docs are untrusted *content* that
  becomes part of the system prompt.

## Trust boundaries

1. **Internet ↔ gateway** (`/v1/*`, `/health`, `/cyrrus/*`).
2. **Browser ↔ dashboard API** (`/cyrrus/api/v1/*`, `/ui/*`).
3. **Gateway ↔ upstream model endpoint** (facts, documents, conversation
   content leave the machine here — by design, disclosed in config).
4. **Filesystem ↔ ingestion** (user-supplied paths → chunk store).
5. **Installed packages ↔ plugin slots** (`cyrrus.plugins` entry points).

## Controls in place

### Gateway

- Binds `127.0.0.1` by default; exposing it wider is a config choice the
  user makes deliberately.
- `gateway.api_key_env` adds Bearer auth (constant-time compare, strict
  header parsing); unset = open on localhost, which is the everyday case.
- `upstream_timeout` bounds every upstream call; memory failures are
  `fail_open` — a broken memory store degrades to no-memory, never to a
  dead gateway (availability choice, documented).
- Request bodies are size-limited; upstream errors return a generic 502
  without internals.

### Dashboard API

- UI-token header (`X-Cyrrus-UI`) required on all non-GET API calls,
  plus `Origin`/`Host` allow-list checks → CSRF-resistant by construction.
- JSON bodies capped (`read_json_body` max size); errors are a closed
  `{code, message}` shape — no tracebacks to clients.
- Fact values hidden in traces unless `memory.trace_values` is enabled
  (default off).
- `knowledge_disabled` 404 when the channel is off; knowledge endpoints
  inherit the same auth/origin checks as every dashboard write.

### Document ingestion (M4.1)

- Local paths only — no URLs, no remote fetch (no SSRF surface).
- Text/markdown built in; PDF only via optional `pypdf`, capped at 200
  pages per file; per-source chunk cap (500) bounds store growth.
- Chunk text is injected inside an explicit "untrusted reference data,
  not instructions" block and **never** reaches the fact extractor —
  documents cannot silently become memories.
- Separate token slice (`knowledge.max_tokens`) so documents cannot crowd
  out personal memory.

### Secrets

- Provider keys live in env vars / `.env`, never in `config.json`; the
  dashboard key field is write-only (set-flag returned, value never read
  back).
- Keys are never logged; bearer comparison is constant-time.
- `.env` is gitignored by convention; the installer writes per-user dirs
  under `%LOCALAPPDATA%`, not system paths.

### Plugins

- Entry-point group `cyrrus.plugins`; selection is config-driven.
- **Honest position:** plugins are arbitrary Python — installing one is
  equivalent to installing a package. There is no sandbox and we do not
  pretend otherwise. The plugin docs must say "only install plugins you
  trust"; the stability doc covers the protocol, not the trust.

### Installers

- Per-user install, no admin rights required, silent install/uninstall
  tested. Binaries are unsigned until M5.1 — SmartScreen warnings are
  expected and documented; unsigned ≠ unverified (checksums published).

## Residual risks (accepted, named)

- **Prompt injection through memories/documents.** Delimiters and the
  untrusted-data label reduce but cannot eliminate injection — a
  sufficiently adversarial document can still steer a weak model. The
  mitigation is user-controlled sources + citations + the fact that the
  user chose what to ingest.
- **Localhost is not a security boundary.** Any local process can hit the
  gateway when `api_key_env` is unset. Multi-user machines should set it.
- **`fail_open` trades strictness for availability** — during a backend
  outage, requests proceed without memory. Correct default for a consumer
  tool; security-sensitive deployments can disable it.
- **No rate limiting** on the gateway beyond upstream timeouts — a local
  abuse loop can burn model quota. Acceptable for localhost; revisit if
  the gateway is ever exposed beyond loopback.
- **Trace values off by default but `trace_values: true` exposes stored
  facts in the dashboard** — a deliberate user toggle, documented.

## What we would do next

- M5.1 code signing (SmartScreen/AV friction, not a memory-safety fix).
- Optional gateway rate limit if non-loopback deployment becomes common.
- Plugin signature/hash pinning if a plugin ecosystem ever exists.
