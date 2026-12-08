# Cyrrus Roadmap

**Status:** v1.2, 2026-12-08 — reconcate with the maintainer's updated master
brief: Phase 3 re-sequenced (consolidation folded into M3.4, topic expiry and
startup merged into M3.5), Phase 4 replaced by Knowledge (RAG) and the library
API, MCP server and several extras dropped, licensing housekeeping added.
v1.1 was approved 2026-12-06.
**Source:** the maintainer's master brief (v1), reconciled against a verified audit of this
repository. Where the brief and the repository disagreed, this file follows the repository and
records the difference in §10.
**Normative:** this file and `PROGRESS.md` are the only sources of milestone scope. Every
milestone prompt is cut from §5.

---

## 1. Product

### 1.1 Promise

Give any AI app a memory you control. Install once; every app you use remembers you, privately,
on your machine — through one local address your apps point at — and you can always see why.

### 1.2 Who it is for

| Audience | Wants | Done looks like |
|---|---|---|
| **Everyday user** (non-developer, local or hosted models in several apps) | Install like a normal app, no terminal, see what is remembered, delete anything | Double-click installer, dashboard opens styled, uninstall removes everything |
| **Developer** (bots, agents, tools) | A library and a gateway that just works, measurable quality, plugins | `pip install`, two-line API, gateway with traces, published benchmark |
| **Self-hoster** (Docker, Raspberry Pi, a server) | Small, secure, scriptable, no surprises | One container or one service unit, loopback default, no telemetry |

### 1.3 Non-goals for the 1.0 cycle

Cloud accounts, team sync, being an LLM, replacing vector databases, and being
a memory or context server for other AI assistants (no MCP server — decided).

---

## 2. Principles (binding)

1. **Local-first and private.** No account, no telemetry, no background network. Network only on
   explicit user action or a user-configured endpoint, always named plainly.
2. **Explainable.** Every injected or dropped fact can be explained (trace). No silent magic.
3. **Never silently lose memory.** Writes are durable or loudly refused; shutdown drains;
   migrations back up first.
4. **Zero-config by default, modular when wanted.** Everything has a working default; every part
   is swappable; nothing is forced.
5. **Honest evidence.** Claims on the website, README and changelog come from measurements anyone
   can rerun. Weaknesses are published as "known limitations".
6. **Calm and safe by default.** Secure by default (loopback, keys, Host/Origin checks);
   destructive actions confirm; no dead-end messages.
7. **Boring reliability.** Fail open to the plain model call rather than break the user's app.

---

## 3. Riskiest assumptions

| Assumption | Cheapest test | Milestone |
|---|---|---|
| Memory actually improves answers | Answer-quality benchmark, fixed small model | M3.1 — **if this fails, stop polishing and fix the engine** |
| Non-developers will install and use it | Five-person install test, watched silently | M2.4 |
| Local-only is a selling point | Ask the same five people | M2.4 |
| Embeddings are worth their weight | Paraphrase recall and cost with a real embedder | M3.2 |
| A library API is useful in real harnesses | The maintainer's own LLM harness is the first customer | M4.2 |
| Local document search (RAG) matters to users | Ship it small, watch whether the maintainer and testers use it | M4.1 |

---

## 4. What 1.0 is

A person downloads `Cyrrus-Setup`, double-clicks, and gets a tray app. Apps point at one local
address. A dashboard shows what Cyrrus remembers per app and per person, why each fact was or was
not sent, and lets them edit, export and delete. Memory is good: it finds paraphrases, knows the
profile of the user, retires outdated and corrected facts, and forgets old topics. It works on
Windows, macOS and Linux, in Docker and on a Raspberry Pi. Developers can swap storage and
retrieval through documented plugins, embed Cyrrus as a library in their own LLM harness, and
point it at their own documents (local RAG). It is signed, documented,
security-reviewed, upgrades safely from every released version, and has a written stability
promise for its config, its HTTP API, its library API and its plugin interface.

---

## 5. Milestones

Each milestone = one branch = one pull request, independently reviewed before merge.
Versions in brackets. Status lives in `PROGRESS.md`, never here.

### Phase 0–1 · Foundations and distribution — **DONE** [0.3.0]

Engine correctness, tests, CI, installers, standalone binaries, Docker, release process.
Evidence: `PROGRESS.md` §2.

### Phase 2 · The app [0.4.0] — **IN PROGRESS, re-sequenced**

Re-sequenced on 2026-12-06 after audit, for two measured reasons:

* `dashboard-api`, `dashboard-ui` and `app-shell` are three **parallel forks of `main`**, not a
  stack. `dashboard-ui` is an ancestor of `app-shell`; `dashboard-api` is an ancestor of neither.
* `app-shell` contains a **second, diverged backend** (`dashboard_api.py` blob `869b394` vs
  `1addf3d`; `dashboard_static.py` `5cca703` vs `2c0546d`), so merging all three as-is produces
  duplicate implementations and conflicting gateway routing.

| # | Milestone | Branch | Owner | Depends on |
|---|---|---|---|---|
| M2.0 | Integration spine | `phase2/integration` | DeepSeek/OpenCode | — |
| M2.1 | Dashboard API + engine hooks | `dashboard-api` (exists), split to `engine/dashboard-hooks` | DeepSeek/OpenCode | M2.0 |
| M2.2 | Dashboard UI against the real backend | `phase2/dashboard-ui` | Antigravity | M2.0, M2.1 |
| M2.3 | App shell and Windows installer | `phase2/app-shell` | DeepSeek/OpenCode | M2.2 |
| M2.4 | Release 0.4.0 | `release/0.4.0` | Maintainer (script) | M2.3 |

#### M2.0 · Integration spine

**Goal:** one tree with exactly one implementation of each dashboard module, on which every
later milestone builds.

**Scope:** merge/cherry-pick work only. Allowed to touch `cyrrus/cyrrus/gateway.py`,
`cyrrus/cyrrus/cli.py`, `cyrrus/packaging/**`, and to move files between branches. Not allowed to
change engine behaviour, the HTTP contract, or any test's assertions.

**Steps:** split the engine delta out of `dashboard-api` onto `engine/dashboard-hooks` (see M2.1);
merge the remaining API branch; merge `dashboard-ui`'s `web/`; port `app-shell`'s `app.py` and
`packaging/windows/**` while deleting its duplicate backend; take `dist-phase2`'s release-asset
work.

**Done when:** `git ls-files | grep -c dashboard_api.py` and the same for `dashboard_static.py`
both return exactly `1`; `test_dashboard_assets.py` passes in a tree that contains `web/`; the
full suite is green on 3.9 and 3.13; `cyrrus/docs/DASHBOARD_API.md` is unchanged on the
integration branch.

#### M2.1 · Dashboard API and engine hooks

**Goal:** the dashboard HTTP API, and separately the engine work that was hiding inside it.

**Measured problem:** the `dashboard-api` branch adds **+1,714 lines across 6 engine files**
(`bm25.py` 169, `config.py` 92, `gateway.py` 725, `memory.py` 225, `projector.py` 216,
`sqlite_backend.py` 378). Pinned keys, `max_df_fraction`, plugin retriever wiring and trace
storage are engine features, and engine features require the benchmark gate.

**Done when:** the engine half is its own branch with its own tests, `bench.py` and `holdout.py`
show no regression, and the dashboard half changes no engine file. The contract file
`cyrrus/docs/DASHBOARD_API.md` is authoritative for both sides and changes only by written
proposal.

#### M2.2 · Dashboard UI against the real backend

**Goal:** a dashboard that is correct against a live gateway, not against fixtures.

**Scope:** `cyrrus/cyrrus/web/**` only (plus `docs/` notes if needed).

**Must be true:** the reported blocking path bug is reproduced **first** and shown failing; a
failing API request never renders as success — mocks stay behind an explicit `?mock=1` dev flag
and errors surface as offline/auth/error states; reason labels come from real trace reason codes;
the UI loads correctly both at `/` and at `/ui/`.

**Done when:** every screen is exercised against `cyrrus serve` with a real memory database,
`test_dashboard_assets.py` proves every referenced asset resolves, and screenshots at
390/768/1280 are attached to the report.

#### M2.3 · App shell and Windows installer

**Goal:** tray app plus `Cyrrus-Setup-<version>-x64.exe`.

**Must be true:** frozen (PyInstaller onedir) asset discovery carries `web/`, and `--smoke` loads
**every** served asset, not just the index; the installer is per-user; silent install, smoke,
silent uninstall leaves nothing behind.

**Done when:** on a clean Windows machine: download the built installer, double-click, install,
dashboard opens styled, first-run setup works, apps connect, uninstall removes everything.
Unsigned-warning steps are documented.

#### M2.4 · Release 0.4.0

**Goal:** the release itself.

**Must include:** version bump on `main`; a changelog entry for 0.3.0 (never written) and for
0.4.0; `INSTALL.md` and root README updated (the current `pip install --pre` wording is now
wrong, because 0.3.0 is the latest stable on PyPI); release script with confirmations; the
five-person install test; the website download button updated **last**, after every link and
checksum is verified.

**Phase 2 acceptance:** a clean Windows machine goes download → install → dashboard → connect an
app → uninstall with nothing left behind, and the five-person test is written up with what each
person did, unprompted.

### Phase 3 · Prove and improve memory [0.5.0] — the engine becomes demonstrably better

| # | Milestone | Gate |
|---|---|---|
| M3.1 | **Answer-quality benchmark.** Stdlib harness over any OpenAI-compatible model (local Ollama by default, model-gated so CI stays offline). Exact-answer questions, no AI judge. Scenarios: updated facts, buried facts, paraphrase, generic questions, corrections, topic switches, multi-user isolation. Compares no memory / full dump / recent-N / BM25 / Cyrrus on answer accuracy and tokens. Three holdout sets written by the reviewer and kept out of the builders' reach. **This is also the evaluation harness for every later phase.** | Published table; harness runnable by anyone |
| M3.2 | **Hybrid retrieval, measured.** Real embedder (Ollama endpoint plus a small local model); paraphrase recall, latency, storage cost; the default decided from the numbers and published | Numbers for on and off |
| M3.3 | **Profile memory.** A small always-considered profile of stable facts (name, place, role, preferences) so generic questions ("tell me about myself") work; editable in the dashboard | "tell me about myself" works |
| M3.4 | **Corrections, negation and consolidation.** "I no longer like pizza", "actually it's Porto": retire matching facts across keys, visible in History, never silent. *Optional* Mem0-style consolidation: the user's own model proposes add / update / delete / no-op decisions for new facts (opt-in, with the privacy note); heuristics remain the default; measured against a labelled set | Before/after on correction scenarios |
| M3.5 | **Topic expiry and startup.** Topic expiry in the main path with measured effect on topic-switch scenarios; index warmed at startup by default; relative performance checks only (never absolute wall-clock thresholds) | Before/after table; relative numbers on 50k facts |

**Phase 3 acceptance:** a published benchmark table with every system compared, honest
limitations, and no regression on the existing bench or the holdouts.

### Phase 4 · Knowledge (RAG) and the library [0.6.0]

| # | Milestone | Notes |
|---|---|---|
| M4.1 | **Document knowledge base (local RAG).** Ingest files and folders (text and markdown built in; PDF through an optional extra), chunking, hybrid retrieval over the same candidate pipeline, a separate token budget slice, citations in the trace, a dashboard page to add and remove sources, a privacy note, and document text treated as untrusted data. Evaluated on a small question set with known answers | Ship it small; watch real use |
| M4.2 | **Stable library API for harnesses.** `remember`, `recall`, `context_for(messages)`; sync and async; history compaction and token budgeting as library functions; documented and versioned; dogfooded by the maintainer's own LLM harness — the first customer | The riskiest Phase 4 assumption is tested here |
| M4.3 | **Compatibility matrix.** A tested list of popular OpenAI-compatible apps that work with the gateway, each with setup notes taken from its official documentation; apps we could not verify are not listed | Verification from official docs only |

### Phase 5 · Trust and 1.0 [0.7 → 1.0]

| # | Milestone |
|---|---|
| M5.1 | Code signing (research free open-source options first) |
| M5.2 | Security review and threat model (gateway, dashboard, plugin loading, document ingestion, secrets, installers) |
| M5.3 | Accessibility audit of the dashboard (keyboard, contrast, screen reader) and fixes |
| M5.4 | Documentation site and README overhaul, matching the Breezy Labs brand |
| M5.5 | Upgrade tests from every released version (database, config, plugins) |
| M5.6 | Stability promise: versioned config schema, HTTP API v1, library API, plugin interface, deprecation policy |
| M5.7 | 1.0: release candidate, rehearsal, stable |

*On demand only (when real users ask):* macOS and Linux app shells, a second storage backend.

### Parked

Dropped for efficiency: MCP server (Cyrrus is not a context provider for other assistants),
chat-history importers, multi-app profiles, first-party plugin packs, Electron/Tauri. The
terminal UI stays archived on its branch (power-user mode, revisit only if asked).

---

## 6. Quality gates

A milestone is done only when all of these are shown:

1. Full test suite green on Python 3.9 and 3.13, with and without numpy, in fresh environments.
2. CI green on every check; workflow scripts pass `bash -n`; no permission widened.
3. No regression on the benchmark and all holdout sets; new behaviour has tests and, when it
   changes quality, a measured before/after table.
4. Outside-in security checks for anything network-facing (Host, token, auth, traversal, size
   limits, secret handling).
5. Packaging proof: wheel contents, installer silent install, smoke test loading every served
   asset, silent uninstall leaving nothing behind.
6. Docs and changelog match reality, with limitations stated; nothing unverified is claimed.
7. Upgrade proof from the previous release's data.

---

## 7. Operating contract (normative)

1. **Evidence rule.** Every number or output in a report is pasted from a real run in that
   session. No reconstruction. Not run = "NOT RUN" and why. `PROGRESS.md` may mark an item done
   only with its commit hash and pasted output.
2. **Push rule.** A tool may push only the one branch its prompt names and must verify with
   `git ls-remote` that the remote equals its local HEAD. No merges, tags, releases or uploads by
   tools. The maintainer (or a release script) publishes.
3. **Scope rule.** Each tool edits only the files its prompt names. Anything outside is a written
   proposal.
4. **Test rule.** Failing test first, shown failing; fresh virtual environments; Python 3.9 and
   3.13; never 3.14; full suite with pytest-asyncio; subsets never count as "all pass".
5. **Reviewer rule.** Every branch is independently cloned and exercised before merge: full
   suite, live server, outside-in checks, and the report's claims compared with reality.
6. **Contract rule.** Cross-tool interfaces (such as the dashboard API) live in one file; neither
   side changes it without a written proposal.
7. **One-source rule.** Names, keys and defaults are verified by grep before they are documented.
   Docs are tested where possible.
8. **Honesty rule.** If a claim cannot be reproduced it does not ship. Weaknesses go under
   "Known limitations".
9. **Safety rules.** No secrets in chat, files or logs; tokens typed only at the tool's own
   prompt; no weakening of any secret scan or auth check; no destructive git operations on shared
   branches.
10. **Minimal manual work for the maintainer.** Publishing steps are scripts with confirmations;
    the maintainer types "yes" and pastes a token, nothing else.

### Roles

| Role | Owns |
|---|---|
| Antigravity | Dashboard and app UI design and frontend, verified in its browser against the real backend |
| DeepSeek on OpenCode | Backend, engine, API, packaging, installer, CI |
| Qoder / Windsurf | Overflow work under the same contract |
| Claude (website chat) | Breezy Labs website and download page |
| Reviewer (this assistant) | Specs, contracts, prompts, independent verification, release scripts |

---

## 8. Branch, merge and ownership policy

* One branch per milestone, branched from the **current** `main`. The audit found checkouts up to
  `main` behind and a detached HEAD in the working repository; always re-fetch before branching.
* Phase 2 merges in order **M2.0 → M2.1 → M2.2 → M2.3 → M2.4**. No branch merges around M2.0,
  because M2.0 is what removes the duplicate backend.
* `cyrrus/docs/DASHBOARD_API.md` is the contract file. Neither side edits it in a milestone
  branch; a proposal is a separate document.
* A milestone branch that touches engine files must carry bench and holdout numbers, or it is
  not reviewable.
* Releases are cut from `release/<version>` after review; `main` is bumped in the same release
  script so its version metadata can never lag PyPI again.

---

## 9. Decisions

**Made (maintainer, 2026-12-08):**

* Licence is AGPL-3.0 until a dual-licensing arrangement exists.
* Roadmap kept lean: MCP server and the other parked extras cut.
* RAG (M4.1) and Mem0-style consolidation (M4.4→M3.4) added; the maintainer's own LLM
  harness is the first library customer.

**Assumed unless the maintainer objects:** the promise in §1.1; everyday user first;
Windows-first for the app until real demand elsewhere; memory quality (Phase 3) before
knowledge/RAG (Phase 4).

**Licensing housekeeping** (not legal advice; confirm with a lawyer before relying on it):
dual licensing later requires owning, or having a licence to relicense, every contribution.
So from the first outside pull request, require a Contributor License Agreement (or an
explicit relicensing grant), keep a list of third-party dependencies and their licences,
and keep copyright headers consistent.

---

## 10. Change log for this document

* **v1.2 (2026-12-08)** — reconciled with the maintainer's updated master brief:
  * Phase 3 renamed "Prove and improve memory" and re-sequenced to five
    milestones: M3.4 gains optional Mem0-style consolidation (opt-in, user's own
    model, privacy note; heuristics stay default), M3.5 merges topic expiry and
    startup/scale, and the standalone extraction-quality milestone (old M3.6)
    is dropped — its opt-in LLM extraction idea lives on inside M3.4's
    consolidation only if it survives measurement.
  * Phase 4 replaced: MCP server dropped (decided); new M4.1 local RAG, M4.2
    stable library API (`remember`/`recall`/`context_for`), M4.3 compatibility
    matrix verified from official docs. Chat-history importers, multi-app
    profiles and first-party plugin packs moved to parked.
  * Phase 5: M5.2 threat model gains document ingestion; M5.6 stability promise
    gains the library API; macOS/Linux shells and second backend become
    on-demand only.
  * §9 rewritten as Made/Assumed plus the CLA/relicensing housekeeping note.
* **v1.1 (2026-12-06)** — reconciled with the audit in `PROGRESS.md` §1–§3:
  * Phase 2 re-sequenced; **M2.0 integration spine added** (three parallel forks, duplicate
    backend in `app-shell`).
  * M2.1 split into dashboard API and `engine/dashboard-hooks`; the measured **+1,714 engine
    lines** now carry the benchmark gate.
  * M2.2 gained the mock-fallback requirement; M2.3 gained the all-assets smoke requirement.
  * M2.4 gained the missing 0.3.0 changelog entry and the stale `--pre` install guidance.
  * M3.1 gained the offline/model-gated requirement so CI stays honest.
  * §8 added (branch and merge policy), because the audit found the repository in a detached
    HEAD with 16 linked worktrees.
* **v1.0** — the maintainer's master brief, unchanged in substance.
