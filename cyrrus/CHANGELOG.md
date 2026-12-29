# Changelog

## Unreleased

Everything below lands after 0.3.0 and is not yet on PyPI. Milestone detail and
measured evidence live in `docs/PROGRESS.md`; API stability commitments are in
`docs/STABILITY.md`.

### Added
- **Dashboard (web UI + local API):** session/fact/trace/history views, settings,
  knowledge page; token-authenticated `/cyrrus/api/v1` surface.
- **Document knowledge base (local RAG):** ingest files/folders (text, markdown;
  PDF via `pip install cyrrus[pdf]`), chunked BM25 retrieval through the same
  candidate pipeline as facts, its own token-budget slice, citations in traces,
  dashboard management. Document text is treated as untrusted data.
- **Stable library API:** `cyrrus.Cyrrus` / `cyrrus.AsyncCyrrus` —
  `remember`, `recall`, `context_for(messages)`, `forget`, `history`,
  `facts`, `sessions` — plus `compact_messages` for deterministic history
  compaction. `LIBRARY_API_VERSION = "1"`.
- **Profile memory:** stable identity/preference facts are always considered
  for generic questions ("tell me about myself"), labelled `profile` in traces,
  editable via config.
- **Spoken corrections:** "I no longer like X" / "actually it's Y" retire
  matching facts across keys (visible in History, never silent); negated
  preferences store as `user_dislike`.
- **Opt-in LLM consolidation:** `memory.consolidation` lets the user's own
  model propose add/update/delete/noop decisions per fact. Off by default;
  measured against a labelled set (see PROGRESS).
- **Topic expiry:** facts not injected for `memory.fact_ttl_days` (default 30)
  stop competing for context — never deleted, shown as `expired` in traces.
  Profile facts exempt.
- **Startup warming:** `warmup_sessions` (default 8) pre-builds retrieval
  indexes on a background thread (~21x faster first retrieve per warmed
  session at 50k facts).
- `docs/`: threat model, stability promise, accessibility audit, compatibility
  matrix, code-signing research, third-party licence inventory, CLA +
  contributing guide.

### Fixed
- `embedding_min_score` now defaults to the measured 0.60 in every path
  (config file, gateway, `Projector`, tools) — previously 0.68/0.7, values
  never measured. Paraphrase recall 1.000 at intact precision.
- Fact vectors are cached in SQLite (`fact_vectors`); semantic queries encode
  only the query, not the corpus.
- Semantic keyword pass now applies the same relative-score floor as keyword
  retrieval; the embedding pass is a capped fallback (`embedding_max_additions=1`)
  instead of an additive noise source.

### Changed
- `memory.embedding_min_score` config default 0.7 → 0.6 (measured value).
- Retrieval remains keyword BM25 by default; embeddings stay opt-in
  (`retrieval: "hybrid"`) at ~100 ms fixed per semantic query on the
  measurement host vs ~2 ms keyword.

## 0.3.0

First stable release. If you are upgrading from `0.2.0`, the `0.3.0b1`-`b6`
pre-releases are rolled up here; the notable changes are below.

### Fixed
- `ask()` stores extracted facts before returning (bounded by `flush_timeout`, default 10 s). Previously the last turn's facts were cancelled when the event loop closed.
- Retrieval ranks all active facts for a session, not only the 100 most recently accessed; `memory_search` uses the same path. Cached indexes no longer go stale after another connection writes.
- The SQLite backend no longer closes a shared connection during a routine WAL checkpoint under load, which could segfault on Linux. File replacement is detected by device and inode, and connection reset is guarded by a lock.
- Gateway context work runs on one persistent event loop; requests no longer fail open or silently skip memory under concurrency. Shutdown drains served turns (`gateway.shutdown_timeout`, default 30 s) and logs anything it could not record.
- Ghost slides expire after exactly `max_ghost_turns`, and memory facts are re-retrieved each turn instead of sticking in the slide tray.
- Python 3.9: asyncio locks are created lazily, so `Projector` can be built outside a running event loop.

### Added
- **Gateway access control:** when `gateway.api_key_env` names an environment variable holding a key, every route except `/health` requires `Authorization: Bearer <key>`, checked in constant time; binding to a non-loopback host without a usable key refuses to start.
- **Experimental embedding retriever (off by default):** enable with `embedding_model=` or `embedder=`; it falls back to keyword retrieval on any error. The text of your stored facts is sent to the embeddings endpoint you configure.
- `cyrrus serve`: a local OpenAI-compatible gateway with `inject`/`manage` modes, session and skip headers, fail-open behavior, `/cyrrus/status`, and `/cyrrus/last` decision traces without prompt text or fact values by default.
- `cyrrus setup`, `cyrrus home`, `cyrrus doctor`, and memory/session/config CLI commands.
- `process_sync()`, `flush_sync()` and `close_sync()` for scripts without an async loop.
- `forget_fact()`, `forget_session()` and `export_facts()`.
- Pluggable `tokenizer`, `renderer`, `fact_extractor` and `history_summarizer`, plus retriever/packer/backend plugin slots. Plugins are loaded only when selected.
- Optional hybrid retrieval (keyword plus embeddings), off by default and experimental.
- Stable installers (`scripts/install.sh`, `scripts/install.ps1`) using `uv`, standalone binaries for Windows/macOS/Linux x64 and arm64, and a Docker image.
- `devtools/bench`: a deterministic, offline injection-quality and latency benchmark (source repository only).

### Changed
- The default database is now a per-user data directory. Set `memory_db_path` or `CYRRUS_DB_PATH` to keep the old location.
- `max_facts_per_session` defaults to unlimited (previously 500); fact values are accepted up to 2000 characters.
- **Selective injection:** only memory facts that score at least `memory.min_relative_score` (default 0.5) times the best score are injected; the best fact is always kept, so fewer facts reach the model than before. On the 20-query holdout set this cut injected tokens from 359 to 192 (46.5% fewer) at the same mean recall (0.830). Setting it to 0 restores the old fill-the-cap behavior.
- Semantic retrieval is opt-in. The default is keyword BM25; `cyrrus[embeddings]` adds fastembed and numpy. `embedding_min_score` controls the cosine threshold.
- Installers no longer pass `--prerelease` by default. Set `CYRRUS_PRERELEASE=1` only to install a pre-release that PyPI does not select automatically.
- Equal-score retrieval ties break by fact key instead of recency, so rankings are deterministic.
- Release workflow uploads stable versionless aliases next to the versioned binaries, and `SHA256SUMS` lists both.

## 0.3.0b6

### Fixed
- **Crash on Linux (and likely macOS):** under concurrent load the SQLite backend could segfault. A routine WAL checkpoint changed the file's ctime, was mistaken for "file replaced", and closed the shared connection while another thread was using it. File replacement is now detected by device and inode, and connection reset is guarded by a lock.
- `ask()` now stores extracted facts before returning. Previously the extraction task was cancelled when the event loop closed, so nothing was remembered. Waiting is bounded by `flush_timeout` (default 10 s).
- Retrieval now ranks all active facts for a session. Previously only the 100 most recently accessed facts were considered, so older facts could never be recalled. `memory_search` uses the same path and is no longer capped at 100.
- Cached search indexes no longer go stale after another process or connection writes to the database.
- Gateway: all context work runs on one persistent event loop. Cross-loop errors previously made requests silently skip memory under concurrency.
- Gateway: shutdown now drains every served turn before stopping, with a configurable `shutdown_timeout` (default 30 s) that logs how many turns could not be recorded. Ctrl+C announces the drain and a second Ctrl+C force-quits. Counters are thread-safe, and oversized request bodies are drained before the 413 so clients do not see a connection reset.
- `ask()` inside a running event loop now raises an error that points to `await bot.process(...)`.

### Changed
- Equal-score retrieval ties are broken by fact key instead of recency, so rankings are deterministic.
- Per-session search indexes are cached with an LRU limit (default 64 sessions / 200,000 documents) to bound memory. An optional background warm-up is available for the gateway.
- Dev utilities moved from ``cyrrus/tools`` to ``cyrrus/devtools`` so the dev folder no longer shadows the ``cyrrus.tools`` module.
- Extended CLI with new commands while preserving existing `init` functionality
- Added `cyrrus/__main__.py` for module execution
- Replaced memory and session tool placeholders with real implementations

### Added
- `devtools/bench`: a deterministic, offline benchmark for injection quality (recall, stale leakage, distractor rate, tokens, latency). Scenarios cyrrus currently fails are marked `[known-weak]` (source repository only).
- Guided `cyrrus setup` wizard, `cyrrus home` menu, arrow-key selection with a
  numbered fallback, and an intro that dissolves into the interface.
- Safer API-key handling: `--api-key-env NAME` stores only the variable name,
  `--api-key-stdin` saves the value only to `.env`, and `--api-key VALUE` is
  rejected with guidance because command lines leak into shell history.
- Local OpenAI-compatible gateway (`cyrrus serve`) with `inject`/`manage` modes,
  tokenizer/summarizer history compaction, session and skip headers, fail-open
  behavior, model rules, and `/cyrrus/last` traces without prompt text.
- `cyrrus doctor` reports onboarding status and config files, gateway
  reachability, and whether the optional hybrid retrieval packages are
  importable.
- Services registry with data-driven service definitions (ollama, lmstudio, llama.cpp, openai, mistral, groq, openrouter, anthropic, custom)
- Configuration system with project and user settings files (`cyrrus.config.json`)
- Precedence: CLI flags > environment variables > project file > user file > defaults
- `.env` file support with automatic `.gitignore` management
- Tools layer with plain functions for models, connection, doctor, memory, sessions, routing
- Real memory and sessions tools layer:
  - `memory_list(session, include_superseded=False)` backed by `export_facts`
  - `memory_search(session, query, limit)` via BM25 / hybrid retrieval returning key, value, and score
  - `memory_forget(session, key)` via `forget_fact`
  - `memory_forget_all(session)` via `forget_session`
  - `memory_export(session, path)` writing JSON
  - `memory_import(session, path)` validating all rows before upsert
  - `sessions()` listing session IDs with active fact counts
  - `MemoryBackend.list_sessions()` default method and `SQLiteBackend` implementation
- CLI commands: `doctor`, `connect`, `services`, `models`, `route`, `memory`, `sessions`, `config`
- Global CLI flags: `--config`, `--db`, `--session`, `--json`, `--no-color`, `--version`, `--yes`
- Secret redaction in configuration display
- Service detection for local services with configurable timeout
- Diagnostic checks via `cyrrus doctor`
- Memory operations: list, search, forget, forget-all, export, import
- Context routing dry run via `cyrrus route`
- Terminal UI layer: capability detection (`cyrrus.ui.caps`), theme/palette
  with ASCII fallbacks (`cyrrus.ui.theme`), generated logo art tiers
  (`cyrrus.ui.art`), and an intro animation (`cyrrus.ui.anim`)
- New CLI commands `cyrrus intro` and `cyrrus logo` plus the `--no-anim`
  flag; `cyrrus ui` respects `ui.animation`/`ui.onboarded`, TTY, CI and
  `CYRRUS_NO_ANIM`, and never animates over stdout (protocol/non-interactive
  mode).

## 0.3.0b5

### Fixed
- Python 3.9: asyncio locks (SessionLocks._meta, SQLiteBackend._init_lock) are
  now created lazily inside async methods, so Projector can be built outside
  a running event loop.
- Extractor values stop at conjunctions: "my name is Alice and I live in Lisbon"
  now stores the name as "Alice" instead of "Alice and".
- Compact renderer no longer shows fact values as keys and keeps the base prompt.

### Added
- `wait_for_extraction` option on `Projector.process()` and `aprocess_stream()`.
- `embedding_min_score` (default 0.68) and hybrid embedding retrieval:
  keyword/alias matches first, then embedding-only matches above threshold,
  de-duplicated by fact id and capped at the limit.
- `forget_fact(session_id, key)`, `forget_session(session_id)` and
  `export_facts(session_id, include_superseded=False)` on Projector,
  MemoryVault, and SQLiteBackend; custom backends get NotImplementedError
  defaults.
- `process_sync()`, `flush_sync()` and `close_sync()`: a synchronous wrapper
  running on a private background event loop thread.

### Changed
- Default database location is now a per-user folder (Windows: %LOCALAPPDATA%,
  macOS/Linux: $XDG_DATA_HOME or ~/.local/share). Set `memory_db_path` or
  `CYRRUS_DB_PATH` to keep the old location, e.g. `memory_db_path="slides_memory.db"`.
- Default and compact renderers now show readable fact labels, so default
  system-message text changed.

## 0.3.0b4

### Added
- Pluggable `tokenizer` (object with `.encode` or a `str -> int` callable) used for all token budgeting.
- Pluggable `renderer` for the system message, plus the built-in `cyrrus.renderers.compact`.
- `projector.last_trace`: a decision trace showing routed slides, ghosts, injected facts, and dropped items with reasons ("over token budget", "over fact cap", "below threshold", "ghost expired").
- Pluggable `fact_extractor` (sync or async; dict or list of pairs) with `extractor_mode="replace"|"merge"`, `extractor_timeout`, and fallback to the built-in extractor on failure.
- Pluggable `history_summarizer` with `summarizer_timeout` and fallback to the built-in compaction.
- `cyrrus.openai_compatible(base_url, model, api_key=None, timeout=120.0)`: provider for llama.cpp, vLLM, LM Studio, Ollama's /v1 and similar servers, with streaming.
- LICENSE file now ships in the wheel and sdist; CI runs on Python 3.9 to 3.13.

### Changed
- Semantic (embedding) retrieval is now opt-in: pass `embedder=` or `embedding_model=`. Previously it loaded automatically when `fastembed` was installed, which could change retrieval results unexpectedly. The default is keyword (BM25) only.
- Trace labels: slides evicted for lack of token budget are now reported as "over token budget"; "ghost expired" is used only when a ghost ages out.
- License metadata is now the SPDX string `AGPL-3.0-only`.

### Notes
- `process()` extracts facts in the background. In short scripts, call `await projector.flush()` (or use `async with Projector(...)`) before exiting, otherwise the last turn's facts can be lost.

## 0.3.0b3

### Added
- Input validation: `session_id` and fact keys must be non-empty and at most 256 characters
  (`ValueError` otherwise); fact values are truncated at 2000 characters.
- Optional `max_facts_per_session` retention cap; when set, the oldest superseded facts are
  evicted first, then the oldest active facts.

### Changed
- `max_facts_per_session` now defaults to unlimited (previously 500).
  Set it explicitly if you rely on automatic pruning.
- Default fact value length limit raised from 500 to 2000 characters.

## 0.3.0b2

### Fixed
- Ghost slides now expire after exactly `max_ghost_turns` ghost turns (previously one turn too long).
  Behavior change: if you tuned `max_ghost_turns`, expect ghosts to leave one turn sooner.
- Memory facts are now retrieved fresh each turn and no longer persist in the slide tray,
  so irrelevant facts stop leaking into unrelated queries.
- Background fact extraction is awaited on shutdown: new `await projector.flush()`,
  `await projector.aclose()` and `async with Projector(...)`.
- Ollama provider no longer blocks the event loop; configurable `timeout`.

### Added
- `max_memory_facts` (default 5) and `max_memory_tokens` to cap injected memory.
- Newer facts supersede older ones; richer built-in extractor ("I moved to X", "I like X", ...).
- Question-style memory retrieval ("where do I live?") via key aliases.
- `cyrrus.adapters.make_chat(projector, llm_call)`: a simple chat wrapper with a Discord example in the README.
