# Stability promise (M5.6)

What "stable" means for each Cyrrus surface, and how breaking changes are
handled. This document is the contract; the code is the implementation.
If they disagree, the code wins and this file gets fixed.

## Versioned surfaces

| Surface | Version marker | Current | Stability |
|---|---|---|---|
| Config file | `schema_version` (top-level int) | `1` | Stable within a major release; unknown keys are preserved, unknown values validated |
| Gateway HTTP API | URL prefix | `/v1/` (OpenAI-compatible), `/cyrrus/api/v1/` (dashboard) | `/v1/*` follows the OpenAI contract; `/cyrrus/api/v1/*` is additive-only within v1 |
| Library API | `cyrrus.LIBRARY_API_VERSION` | `"1"` | `Cyrrus` / `AsyncCyrrus` public methods + `compact_messages` are the contract; everything else private |
| Plugin protocols | duck-typed `Retriever` / `Packer` / `MemoryBackend` | unversioned | Best-effort stable; see policy below |
| Trace format | keys in `bot.last_trace()` / `trace/last` | evolving | Additive only within a major release |

## Deprecation policy

1. **Additive changes ship anytime** — new config keys, new trace fields,
   new endpoints, new optional plugin kwargs. Existing behaviour is
   unchanged.
2. **Breaking changes get a deprecation window** — at least one full
   minor release (0.x) or one major release (1.x+) with a runtime
   `DeprecationWarning` or a documented config alias before removal.
3. **Removals are changelogged** — every removed/renamed surface is
   listed under "Breaking changes" in the release notes with the
   migration path.
4. **Data is never silently migrated destructively** — database and
   config upgrades are additive; downgrades keep working for data written
   by older versions where feasible.

## What is NOT covered

- `cyrrus.tui` (archived branch), `devtools/`, `examples/`, dashboard
  mock fixtures — internal/dev surfaces, no stability guarantee.
- Third-party plugin implementations — the *protocol* is stable-ish; a
  plugin author pins against a cyrrus version like any dependency.
- The OpenAI-compatible upstream contract — we implement it, we don't
  own it.

## Current known soft edges

- Plugin protocols have no explicit version integer; if a signature must
  change, plugins get `**kwargs` tolerance first (the core already passes
  tuning kwargs plugins may ignore).
- `knowledge` config section was added in the 0.4.0 line; `schema_version`
  stays `1` because additions are backward-compatible by rule 1.
