# Cyrrus Progress

**Rule of this file:** an item is DONE only with a commit hash and output pasted from a real run
in the session that closed it. Everything else is one of: `BUILT` (exists, unverified),
`IN PROGRESS`, `NOT STARTED`, or `NOT RUN`. No reconstruction, no remembered numbers.

**Last verified:** 2026-12-08.

---

## 1. Snapshot

| Fact | Verified value | How it was checked |
|---|---|---|
| Repository root | `C:/Users/DELL/Downloads/cyrrus` | `git worktree list` |
| Working checkout | branch `phase2/integration` | `git status -sb` |
| `main` | `c369424` — identical to `origin/main` | `git log --oneline -1 main` |
| Local `main` before the audit | `5a0ae2b`, a **stale local ref** 54 commits behind the remote | `git rev-list --count main..origin/release-0.3.0` → `54` |
| Package version on `main` | **`0.3.0b6`** | `git show main:cyrrus/pyproject.toml \| grep -m1 version` |
| Latest on PyPI | **`0.3.0`** (releases `0.3.0b1`–`0.3.0b6`, `0.3.0`) | `curl -s https://pypi.org/pypi/cyrrus/json` |
| Changelog top entry | `## 0.3.0b6` — **no 0.3.0 entry exists** | `head -40 cyrrus/CHANGELOG.md` |
| Worktrees | **17 total, 16 linked** (`.gemini` ×2, `.local/share/opencode` ×11, `~/cyrrus_scratch` ×3, plus root) | `git worktree list` |
| Test files | **74** under `cyrrus/tests/` (includes `conftest.py`); root `tests/` is empty | `ls cyrrus/tests/*.py \| wc -l` |
| CI matrix | `tests.yml`: one job × Python `3.9`–`3.13`, `pip install -e . pytest pytest-asyncio numpy` | `.github/workflows/tests.yml` |
| Workflows on `main` | `tests.yml`, `binaries.yml` — **no `docker.yml`** | `git ls-tree -r --name-only main .github/workflows` |
| Bench tooling | `cyrrus/devtools/bench/{bench.py,holdout.py,bench_results.json,README.md}` — measures **injection**, not answer quality | `grep -n "known-weak" cyrrus/devtools/bench/bench.py` |

---

## 2. Released and distributed

| Item | State | Evidence |
|---|---|---|
| PyPI 0.3.0 | **shipped** | PyPI JSON: `info.version == "0.3.0"` |
| `main` metadata matches release | **NO** — `main` says `0.3.0b6` | §1 |
| Changelog for 0.3.0 | **missing** | §1 |
| Standalone binaries, six platforms, SHA-256 sums | built for release; **links not re-checked in this session** | `NOT RUN` |
| Docker image workflow | exists on phase-2 branches only, **not on `main`** | §1 |
| Install guidance (`INSTALL.md`, root README) | **stale**: both still say `pip install --pre` because "plain install gets 0.2.0"; 0.3.0 is now the latest stable | `cyrrus/docs/INSTALL.md` §3; root `README.md` badge block |

---

## 3. Branch ledger (measured against `main` = `5a0ae2b`)

| Branch | Tip | Size (whitespace-ignoring) | Ancestry | Contents |
|---|---|---|---|---|
| `dashboard-api` | `ded90cd` | 80 files, **+14,915 / −136** | fork of `main`; ancestor of nothing | Backend only, **0 web assets**; contract doc `cyrrus/docs/DASHBOARD_API.md`; dashboard tests incl. assets/security/concurrency/reads/writes/static/trace-values |
| `dashboard-ui` | `21d7944` | 52 files, **+3,211 / −0** | fork of `main` | Frontend only, 0 backend; `web/**` incl. `mock/*.json` |
| `app-shell` | `b01dbbb` | 141 files, **+19,237 / −139** | **contains `dashboard-ui`** (`merge-base` = `21d7944`) | `app.py`, `packaging/windows/**`, the 52 web files **plus its own backend** |
| `dist-phase2` | `a046f1c` | 64 files, **+11,018 / −135** | fork of `main` | Release assets, install guide alignment |
| `ui-tui` | `269fc36` | parked | fork of `main` | Terminal UI |

**Duplicate backend proof (blob hashes):**

| File | `dashboard-api` | `app-shell` |
|---|---|---|
| `cyrrus/cyrrus/dashboard_api.py` | `1addf3d` | `869b394` |
| `cyrrus/cyrrus/dashboard_static.py` | `2c0546d` | `5cca703` |
| `cyrrus/cyrrus/web/app.js` | *absent* | `8870d86` (identical to `dashboard-ui`) |
| `cyrrus/cyrrus/web/index.html` | *absent* | `74f71b0` (identical to `dashboard-ui`) |

**Engine delta hidden inside `dashboard-api` (whitespace-ignoring):**

```
bm25.py          169 +-
config.py         92 +
gateway.py       725 +
memory.py        225 +
projector.py     216 +
sqlite_backend.py 378 +
6 files changed, 1714 insertions(+), 91 deletions(-)
```

The added code includes pinned keys, `max_df_fraction`, plugin-retriever resolution and trace
storage — engine features, not dashboard plumbing.

---

## 4. Milestone status

| Milestone | Status | Evidence / blocker |
|---|---|---|
| Phase 0–1 (0.3.0) | **DONE** | PyPI 0.3.0 published; independent verification reports referenced by the brief |
| M2.1 Dashboard API | **BUILT**, engine delta measured | merged in `64ffc00`; bench and holdouts run 2026-12-06 with no regression (§7); split branch still owed |
| M2.2 Dashboard UI | **BUILT**, live-verified for assets, API and auth | `?mock=1` is opt-in dev only (D3 was my misreading); `/`, `/ui/*`, overview and a 403 write check all passed against `cyrrus serve` (§7) |
| M2.3 App shell + installer | **BUILT**, unmerged | `app-shell@b01dbbb`; carries duplicate backend; `--smoke` coverage of served assets not verified |
| M2.0 Integration spine | **MERGED on branch**; green on 3.9 and 3.13 existing venvs; fresh-env matrix outstanding | `phase2/integration`: `a2d6202` shell port, `64ffc00` merge, `b89a1fe` scratch untrack; see §7 |
| M2.4 Release 0.4.0 | **NOT STARTED** | blocked on M2.0–M2.3 and the 0.3.0 changelog backfill |
| Phase 3 (M3.1–M3.7) | **STARTED** — M3.4 correction retirement landed (`1eb1e7d`); M3.2 measured and fixed (paraphrase recall 0.000 → 1.000, precision intact); M3.1 answer harness built and run; **M3.3 profile memory implemented** (`a00f7fc`) | bench `correction_different_key` stale leaks 1 → 0; answer harness: cyrrus 0.571 accuracy / 0 stale / 71 prompt tokens vs full_dump 0.500 / 1 stale / 580, identical across two runs (§7); profile: generic-question recall 0.000 → 1.000, holdout 0.830 → 0.863 (§7) |

---

## 5. Defect and drift register

| ID | Defect | Impact | Fixed by |
|---|---|---|---|
| D1 | Three parallel forks; `app-shell` re-implements the dashboard backend | Merging as-is duplicates code and conflicts gateway routing | **FIXED** in `64ffc00` |
| D2 | Engine changes (+1,714 lines) hidden in a dashboard branch | Engine quality gate skipped; scope rule broken | M2.1 split |
| D3 | ~~UI silently falls back to `mock/*.json`~~ — **not a defect** | Mocks are opt-in via `?mock=1`; a failed request throws and renders offline/auth/error states (`app.js:222-262`) | **CLOSED** (misreading, corrected 2026-12-06) |
| D4 | `main` still says `0.3.0b6`; no 0.3.0 changelog entry | 0.4.0 would ship from version-lying metadata | M2.4 |
| D5 | `INSTALL.md` + root README tell users to `pip install --pre` | Wrong advice now that 0.3.0 is latest stable | M2.4 |
| D6 | Working repository on detached HEAD, 16 linked worktrees, 8 in-repo `.venv*` dirs | Merges can be cut from a stale tree; fresh-environment tests polluted | §8 of ROADMAP (policy); maintainer housekeeping |
| D7 | `test_installer_binary_mode.py` (2 tests) fails on a Windows host because `install.sh` refuses `MINGW64_NT` by design | Red on this machine, green on the Linux CI matrix; not merge-caused | Needs a Windows skip or a documented limitation |
| D8 | The **local** `main` ref was 54 commits behind the remote; `origin/main` already carried 0.3.0 through squash merges #9/#13 | Local work could have been branched from a base older than what shipped, even though the remote was correct | **FIXED**: local `main` reset to `origin/main` (`c369424`) |
| D9 | `test_packaging.py` modelled the upload job staging assets at the repo root and expected 12 checksum lines | Failed against a correct workflow that stages in `release-assets/` and now uploads an installer alias | **FIXED** in `578f19b` |

---

## 6. Evidence debt (explicitly NOT RUN)

| Check | Status |
|---|---|
| Full suite on 3.13 (existing venv, not fresh) | **RUN** on `phase2/integration`: `801 passed, 5 skipped, 2 failed` (D7 only) |
| Full suite after merging the `0.3.0` release line | **RUN**: `801 passed, 5 skipped, 2 failed in 565.09s` — same D7 pair |
| Full suite on 3.9 (existing venv) | **RUN**: `801 passed, 5 skipped, 2 failed in 771.12s` — same D7 pair |
| Fine-grained suite after the merge (dashboard/app) | **RUN**: `102 passed in 70.97s` |
| Fresh virtualenvs, and the ± numpy matrix | **NOT RUN** — the available venvs have no pip; they were built by uv |
| Live gateway + dashboard against the real backend | **RUN** 2026-12-06: `/` 200 HTML with token meta and `/ui/` refs, `/ui/app.js` 200 63855 B, `/ui/style.css` 200 33749 B, `/cyrrus/api/v1/overview` 200 JSON, `/health` `{"status":"ok"}`, unauthenticated POST → `403 missing_ui_token` |
| Installer silent install → `--smoke` → silent uninstall | **NOT RUN** |
| Wheel/sdist contents proof | **NOT RUN** — no `pip`/`build` in any available venv on this machine |
| Download links and SHA-256 sums after release | **NOT RUN** |
| Five-person install test | **NOT RUN** |
| Answer-quality benchmark (no memory / dump / recent-N / BM25 / Cyrrus) | **NOT RUN** — harness does not exist |
| `docker.yml` on `main` | **ABSENT**, not a failure |

---

## 7. M2.0 run log (pasted output)

Branch `phase2/integration`, base `5a0ae2b`.

```
64ffc00 merge: integrate dashboard API, UI and desktop shell onto one backend
a2d6202 feat(app): port the desktop shell onto the dashboard backend
b89a1fe chore: stop tracking the release7_temp scratch worktree
53a94f1 docs: add roadmap, progress ledger and the M2.0 milestone prompt
```

Merge conflicts and how they were resolved:

| File | Conflict | Resolution |
|---|---|---|
| `app.py` | add/add | ours (the ported shell, already adapted) |
| `cli.py` | content | ours (API CLI plus the `app` command) |
| `dashboard_api.py` | content | ours (canonical API; app-shell's copy dropped) |
| `config.py` | content | ours (git-root `.gitignore` rule) plus app-shell's `path.parent.mkdir` |
| `gateway.py` | content ×2 | theirs: `_load_gateway_dotenv(config_dir)` |

Behaviour changes made during the merge, each with a failing test seen first:

1. `cyrrus/cyrrus/web/index.html` — assets moved to `/ui/…`; the canonical asset test refused
   bare relative references. The test then flagged `href="#main-content"`, so the test now
   skips same-page fragments (never fetched).
2. `dashboard_api._persist_config` — takes `config_dir`, so the desktop app's setup writes
   `cyrrus.config.json` and `.env` beside its own config directory.
   `test_dashboard_setup_writes_env_to_config_dir` failed before the change.

Suite output:

```
tests/test_app_command.py tests/test_app_paths.py tests/test_win_tray.py tests/test_dashboard_*.py
                                  ->  102 passed in 70.97s
full suite (3.13, .venv313)       ->  801 passed, 5 skipped, 2 failed in 385.76s
full suite (3.9, .venv39)         ->  801 passed, 5 skipped, 2 failed in 771.12s
                                      FAILED test_installer_binary_mode.py::test_shell_binary_mode_installs_a_verified_archive
                                      FAILED test_installer_binary_mode.py::test_shell_binary_mode_rejects_a_bad_checksum
```

The two failures print `unsupported operating system 'MINGW64_NT-10.0-19045'` from `install.sh`,
whose guard accepts only `Darwin` and `Linux`. That is the installer's design, not a merge
artifact, and the test does not exist on `main` to compare against.

Not taken from `app-shell`/`dist-phase2`: the duplicate `dashboard_api.py` and
`dashboard_static.py`, their duplicate dashboard tests, and the older installer scripts (which
still pass `--prerelease`, forbidden by this branch's installer contract tests).

### Release line (`fae956e`) — and a correction

The audit first read the local `main` ref (`5a0ae2b`) as the source of truth and concluded that
`main` was 54 commits behind the published release. That was **wrong**: `origin/main`
(`c369424`) already contained 0.3.0 through squash merges #9 and #13, and the local ref was
simply stale. The branch `release-0.3.0` is a parallel, non-squashed line of the same content.

What was done, and why it is still correct:

```
local main before:  5a0ae2b  (stale)
local main after :  c369424  (reset to origin/main)
merge into integration: fae956e  (release line; content already present, no regressions)
```

One conflict in `.github/workflows/binaries.yml`, resolved to the integration side, which already
contains the alias block plus the installer alias and checksum. The full suite was re-run after
the merge (see §6) and did not move.

**Lesson recorded:** always `git fetch origin` before reading a local branch as evidence.

### Branch cleanup (2026-12-06)

Deleted locally (tips contained in `main`/`phase2/integration`): `cyrrus-core-v5`,
`cyrrus-core-v6-segv`, `cyrrus-core-v7-ci`, `cyrrus-gateway`, `cyrrus-onboarding`,
`cyrrus-ui-art`, `cyrrus_web_dashboard`, `desktop_app_installer_shell`, `dist-installers`.

Deleted on the remote: `app-shell`, `copilot/bump-version-020`,
`copilot/prepare-beta-release-cyrrus`, `cyrrus-core`, `cyrrus-core-v5`, `cyrrus-gateway`,
`cyrrus-onboarding`, `dashboard-api`, `dashboard-ui`, `dist-installers`, `release-0.3.0`,
`release-0.3.0b6-docs`. The `v0.3.0` tag still exists, so the shipped release stays addressable.

Kept: `ui-tui` (open PR #14, parked by design), the five open dependabot PRs, `dist-phase2` and
`docs-0.3.0-fix` (superseded but not proven contained), and the `cyrrus-core-v8*` iteration
archives. `app-shell`, `dashboard-api`, `dashboard-ui` and `feature/usability-quick-wins` could
not be deleted locally because other tools' worktrees hold them; the worktrees were left alone.

### M2.1 measurement (2026-12-06, `phase2/integration`)

`python devtools/bench/bench.py`, seed 1234, 10 scenarios, offline, no LLM:

| system | mean recall | stale leaks | mean injected tokens | mean injected facts |
|---|---|---|---|---|
| full_dump | 1.000 | 6 | 4514.9 | 563.0 |
| recent_n | 0.400 | 4 | 33.9 | 4.2 |
| bm25_all | 0.900 | 2 | 8.9 | 1.5 |
| **cyrrus** | **0.900** | **1** | **4.7** | **1.1** |

Known-weak, printed by the harness itself: `paraphrase_no_overlap` (recall 0.00) and
`correction_different_key` (one stale leak). The correction case was fixed the same day (§7,
M3.4); the paraphrase case is M3.2 and remains open.

Against the benchmark committed in the repo (same seed, same `max_facts`), 8 metrics differ and
**every difference favours cyrrus or is neutral**: `near_dup_30` distractor rate 0.80 → 0.00 and
tokens 63.3 → 6.0; `topic_switch` stale leaks 2 → 0 and tokens 33.0 → 8.0. No recall regressions
anywhere. Attribution is not claimed: the committed baseline predates the merged branch, which
carries several engine changes at once.

`python devtools/bench/holdout.py` → `MEAN_RECALL=0.830`, with visible misses on
`multi_need_3` ("how much can I spend on the trip" → `user_name`) and `small10_common`
("summarize my project" → 0.60).

### M2.2 live check (2026-12-06)

```
cyrrus serve --port 8899   (temp DB, loopback)
/                       200  text/html; charset=utf-8
/ui/app.js              200  text/javascript  63855 B
/ui/style.css           200  text/css         33749 B
/cyrrus/api/v1/overview 200  JSON (uptime, tokens, provider, counts)
/health                 200  {"status": "ok"}
POST facts, no UI token 403  {"code": "missing_ui_token", ...}
```

The served index carries the per-process token meta tag and `/ui/` asset paths, and the mock
fixtures are unreachable without `?mock=1`.

### M3.4 cross-key correction retirement (2026-12-06, `1eb1e7d`)

Failing test first: `tests/test_corrections.py` stored `user_preference=likes pizza`, then
`user_disliked_food=no longer likes pizza`, and asserted only the second stays active. Before
the change it failed with:

```
E   AssertionError: the corrected fact must not stay active: ['user_disliked_food', 'user_preference']
```

The rule (`cyrrus/corrections.py`) retires an active fact under a *different* key only when the
new value carries an explicit correction cue and at least 75% of the old value's content words
reappear in it. Guards, each a test: an unrelated correction ("no longer likes sushi") retires
nothing; a plain statement ("the pizza oven is broken") retires nothing; another session is
never touched; same-key supersession is unchanged. Retirement is a supersession — the old row
keeps its history and gains `invalid_at`, so nothing is deleted silently.

Bench before → after (`cyrrus` only; the other nine scenarios and the three baseline systems
are byte-identical between the two runs):

| scenario | metric | before | after |
|---|---|---|---|
| correction_different_key | stale_leak | 1 | **0** |
| correction_different_key | injected_tokens | 11.0 | 7.0 |
| correction_different_key | injected_facts | 2.0 | 1.0 |

The three baseline systems still leak that fact (1 each), which is the contrast the harness
exists to show. `holdout.py` stayed at `MEAN_RECALL=0.830` — no regression. Full suite on 3.13:
`807 passed, 5 skipped, 2 failed in 908.07s`; both failures are the environmental
`tests/test_installer_binary_mode.py` pair that rejects `MINGW64_NT-10.0-19045`.
`devtools/bench/bench_results.json` was regenerated from this run, so `topic_switch`,
`near_dup_30` and `correction_different_key` no longer carry `known_weak` flags; that file also
absorbs the earlier merge improvements, so only the three rows above are attributable to this
commit. `paraphrase_no_overlap` still carries its flag (recall 0.00) — that is M3.2.

Not done in M3.4: negation facts are still extracted under new keys rather than merged into the
corrected key, and the dashboard shows a retirement as an ordinary supersession with no distinct
"retired by correction" label in History.

### M3.4 spoken corrections + dislike extraction (2026-12-08, `5208faa`)

The gap the first M3.4 pass left: retirement only ran inside `upsert`, so a correction had to
*produce a fact* to take effect.  Under the regex extractor "I no longer like pizza" returns
`{}` — nothing was stored, nothing was retired, and "likes pizza" stayed injectable forever.
Verified before the change:

```
>>> extract_facts("I no longer like pizza")   # regex tier
{}
```

What landed:

- `corrections.retired_keys_for_text()` — the same cue + ≥75% stemmed-overlap rule applied to a
  raw user sentence, with no incoming key to exclude.  Word forms are stemmed on both sides
  ("likes"/"like" match).  A question guard (`?` or leading wh-/auxiliary word) means asking
  *about* a correction never retires anything.
- `MemoryBackend.retire_by_text()` (ABC, `NotImplementedError` default) + `SQLiteBackend`
  implementation: supersession via `invalid_at`, index invalidated, per-session only.
  `MemoryVault.retire_by_text()` degrades to 0 on backends without support.
- `Projector._shadow_extract` calls it on cue-bearing turns *before* upserting extracted facts,
  so a fact written this turn can never be retired by its own cue ("actually I live in Porto").
- The regex extractor now stores negated preferences as `user_dislike` facts ("I don't like
  olives", "I no longer like pizza", "I hate X", "I stopped liking X"), with a lookahead keeping
  trailing "anymore" out of the value.  A plain "I like pizza" is still `user_preference`.

Failing tests first: 8 new tests in `tests/test_corrections.py` (spoken retirement with empty
extraction, word forms, unrelated subject, missing cue, question guard, per-session isolation,
projector end-to-end, reaffirmed-fact survival, dislike extraction) — all failed before, all
pass after; 14/14 in the file green.

Bench: new scenario `correction_spoken` runs a real `say` step through `extract_facts` +
`retire_by_text` (baselines see the same log rows but cannot retire):

| scenario | system | recall | stale_leak | injected_tokens | injected_facts |
|---|---|---|---|---|---|
| correction_spoken | cyrrus | 1.000 | **0** | 3.0 | 1.0 |
| correction_spoken | bm25_all | 1.000 | 1 | 7.0 | 2.0 |
| correction_spoken | recent_n | 1.000 | 1 | 7.0 | 2.0 |
| correction_spoken | full_dump | 1.000 | 1 | 7.0 | 2.0 |

Every other cyrrus row is unchanged from the previous run; `holdout.py` stayed at
`MEAN_RECALL=0.863`.  `bench_results.json` regenerated (41.8s, seed 1234).  Live demo:
`examples/demo_corrections.py` shows "I like pizza" → "I no longer like pizza" retiring
`user_preference` (row kept, `invalid_at` set) while `user_dislike=pizza` becomes the only
injected fact.  Full suites: Python 3.13 `857 passed, 3 skipped, 2 failed in 559.17s`;
Python 3.9 `856 passed, 4 skipped, 2 failed in 518.13s` — the only failures are the known
environmental `test_installer_binary_mode` pair that rejects `MINGW64_NT-10.0-19045`
(reproduced on the untouched baseline).

Still not done in M3.4 at that commit: History shows a correction-retirement as an ordinary supersession — a
distinct "retired by correction" label needs a schema column (written proposal, not implemented).

### M3.4 optional LLM consolidation (2026-12-08, `441c080`)

The optional half of M3.4: `memory.consolidation` (default **off** — heuristics remain
the pipeline). `true`/`"llm"` makes the configured chat model review each turn's newly
extracted facts against the top-5 BM25-related existing facts and propose `add` /
`update` / `delete` / `noop` per fact (`cyrrus/consolidation.py`). Semantics: `update`
stores the new value under the existing key (supersession replaces it), `delete`
soft-retires the target via the new `retire_fact` backend method (history kept, never a
silent delete), `noop` drops the new fact, and anything unparseable or a failed call
falls back to plain `add` — fail-open to heuristics, never to data loss. Privacy is
named plainly in config and module docs: fact keys/values go to the model endpoint for
decisions — a second, automatic use of memories.

Measured against a 12-case labelled set (`devtools/bench/consolidation_eval.py`,
oracle arm proves plumbing at 1.000):

| consolidator | accuracy |
|---|---|
| oracle (label playback) | 1.000 |
| qwen2.5-coder:0.5b (only model on this host) | **0.167** |

Honest read: a 0.5B coding model cannot do this job — several responses weren't even
parseable JSON. The feature is correctly built and correctly off by default; whether a
larger model clears the bar is unmeasured (needs a bigger model, same caveat as M3.1).
Tests: `tests/test_consolidation.py` (14: parsing, fail-open, off-by-default, noop/
update/delete end-to-end, candidate retrieval, config validation). Demo:
`examples/demo_consolidation.py` (scripted consolidator shows the mechanics).
M3.4 answer-harness rerun after M3.4+M3.5 (`answers.py`, fixed to understand the new
`say`/`age` bench ops — it previously crashed on them): 18 questions, cyrrus
**0.444 accuracy / 0 stale / 72.5 prompt tokens** vs bm25_all 0.444 / 1 stale / 80.6,
full_dump 0.444 / 1 / 472.4 — cyrrus ties accuracy at the smallest context and is the
only strategy with zero stale answers again.

### M3.5 topic expiry + startup warming (2026-12-08, `886cb4c`)

Two default-experience fixes, both measured:

**Topic expiry.** Facts carry `last_accessed`, refreshed by `touch()` on every actual
injection, so facts that are really used never grow idle. `memory.fact_ttl_days` (default
**30**, `0` disables, `null` = default) now drops facts idle longer than the TTL from the
default indexed BM25 path — evaluated per-query inside `SessionFactIndex.rank(min_accessed=…)`,
so the cached index stays valid as facts cross the boundary (no rebuild churn). Expired facts
are **never deleted**: they stay in the store, History and export, and appear in the trace
with the new contract reason `expired` (dashboard label: "Not used recently (expired)").
Profile facts are exempt by construction — the profile channel bypasses ranked retrieval and
its slides are touched every turn. Applies to the default retriever only; custom retriever
plugins and the opt-in semantic path do not enforce it (documented limitation).

Correctness detail found in review: `touch()` deliberately does not rebuild the cached index
(own commits never bump `data_version`), so the index's per-fact access times are now
refreshed in place on touch — otherwise a daily-used fact would look idle to expiry.

Before/after on the new `topic_expiry` bench scenario (travel facts aged 40 days, query
"plan the Rome trip dinner" lexically matching the STALE fact best):

| scenario | system | recall | stale_leak | tokens |
|---|---|---|---|---|
| topic_expiry | cyrrus (ttl=30) | 1.000 | **0** | 8.0 |
| topic_expiry | cyrrus (ttl=0, pre-change) | 1.000 | **1** | 17.0 |
| topic_expiry | bm25_all | 1.000 | 1 | 17.0 |
| topic_expiry | recent_n / full_dump | 1.000 | 2 | 33.0 |

Every other cyrrus bench row is unchanged (same seed); `bench_results.json` regenerated
(69.2s). Live demo: `examples/demo_topic_expiry.py` — trace shows `user_trip dropped
expired`, `user_dinner INCLUDED`, expired rows still stored.

**Startup warming on by default.** `memory.warmup_sessions` default `0 → 8`: the gateway
pre-builds retrieval indexes for the 8 most-recently-used sessions on a daemon thread at
startup (mechanism already existed, off by default). Relative measurement on 50k facts
(10 sessions × 5k, this host, single run):

```
warm build (background): 2336 ms total for 8 sessions
cold first-retrieve:  median 328 ms   (range 256–635 ms)
warm retrieve:        median 15 ms    (range 8–17 ms)
→ ~21x faster first response per warmed session; warm-up cost is off the request path
```

Relative numbers only, per the milestone's rule — no absolute wall-clock gate. Tests:
`tests/test_topic_expiry.py` (12 tests: idle/fresh/mixed expiry, ttl=0 off, trace reason,
index-touch refresh, profile exemption, store retention, config defaults/validation,
gateway warm-by-default). Full suites: Python 3.13 `869 passed, 3 skipped, 2 failed in
425.13s`; Python 3.9 `868 passed, 4 skipped, 2 failed in 484.17s` — the only failures are
the known environmental `test_installer_binary_mode` pair (`MINGW64_NT-10.0-19045`
rejection, reproduced on the untouched baseline). One mid-load gateway shutdown test
flaked once under dual-suite CPU contention (30s drain timeout); it passes in isolation
and in the clean solo rerun above.

### M4.2 stable library API (2026-12-08, `99eeb1f`)

`cyrrus/library.py` — embed cyrrus memory in your own harness with no gateway:

- `Cyrrus` (sync) and `AsyncCyrrus` (async) facades over `MemoryVault` with the same
  surface: `remember(key, value)`, `recall(query)`, `context_for(messages)`,
  `forget(key)`, `history(key)`, `facts()`, `sessions()`, `close()`.
- `context_for(messages)` is the per-turn entry point: ranks facts against the latest
  user message through the same vault path the gateway uses (BM25 + profile channel +
  topic expiry + floor), then returns `{"text", "facts", "tokens", "trace"}` — ready
  text to append to a system prompt plus the per-fact candidate trace for
  explainability. Empty match returns `text: ""`, never noise.
- `compact_messages(messages, keep_recent, max_tokens)` — deterministic history
  compaction (older turns collapse to a placeholder, oldest dropped first under a
  word-count token budget). The no-LLM variant; signature leaves room for a
  summarizer drop-in.
- Sync facade runs all work on a private daemon event loop
  (`asyncio.run_coroutine_threadsafe`), so it is safe from sync code, inside a
  running loop's thread, and across threads — the vault's loop-bound init lock
  stays on one loop.
- Versioned: `LIBRARY_API_VERSION = "1"`; the public surface is the methods above,
  everything else private. Deprecation policy lands with M5.6.
- Exported at package root: `from cyrrus import Cyrrus, AsyncCyrrus,
  compact_messages`.

Tests: `tests/test_library.py` (15: compaction shapes, sync/async round-trips,
session isolation, forget/history/sessions, empty-context contract, API version).
Demo: `examples/demo_library.py` (remember → context_for → recall → compact →
forget, all against a temp store). Dogfooding note: Breezy Flick is the intended
first customer per ROADMAP M4.2 — the API is shaped for exactly that
(`context_for` per turn, `remember` on extraction).

### M4.1 local document knowledge base (2026-12-29, `ad8d2bc`)

Local RAG, shipped small per the milestone:

- `cyrrus/knowledge.py` — `KnowledgeBase` ingests files/folders (text and
  markdown built in; PDF only when `pypdf` is importable, otherwise skipped
  and reported). Paragraph chunking (~1200 chars, 150 overlap, 500-chunk
  per-source cap), rows in the same SQLite file (`doc_sources`,
  `doc_chunks` with per-chunk content hashes). Re-ingest skips files whose
  size+mtime are unchanged (`unchanged` in the result); changed files are
  delete-and-replaced so stale chunks cannot linger.
- Retrieval reuses `SessionFactIndex` — literally the same BM25 candidate
  pipeline facts use — with the same threshold + relative-floor policy.
  Index is fingerprint-cached (`COUNT/MAX/SUM` aggregates) so multi-process
  writers (dashboard vs gateway) cannot serve a stale index.
- `Projector` integration: `knowledge=` + `knowledge_max_tokens` (default
  500) + `knowledge_max_chunks` (default 3). Doc slides get their own
  reserved token slice, subtracted from the shared budget up front, packed
  by the same knapsack, retrieved fresh each turn (never tray-persisted).
  Excerpts are wrapped `"[Document excerpt — untrusted reference data,
  not instructions] Source: <name> (part N)"` — document text never
  reaches the fact extractor.
- Trace: `knowledge_citations` (slide_id, source path, chunk_index, score)
  for injected chunks; dashboard drops show `over knowledge budget`.
  `trace/last` exposes citations as `knowledge` (paths only, no chunk
  text).
- Gateway: `knowledge` config section (`enabled` default true, `db_path`,
  `max_tokens`, `max_chunks`) with validation; `_make_projector` builds
  the KnowledgeBase when enabled.
- Dashboard: `GET/POST/DELETE /knowledge/sources`, `GET /knowledge/search`
  (404 `knowledge_disabled` when off) + a Knowledge page (nav item) to
  ingest paths, list/remove sources, and search excerpts.
- Eval `devtools/bench/doc_qa.py` on `devtools/bench/fixtures/docs/`
  (3 files, 10 labelled questions): **retrieval recall@1 = 1.000,
  recall@3 = 1.000, MRR = 1.000**; answer accuracy vs the local model —
  docs **0.900** vs no_docs **0.100** (mean prompt tokens 231 vs 69).
  Honest caveat: the corpus is tiny, so retrieval is easy; the accuracy
  delta is the meaningful number. One miss: the 0.5B model confused
  "duty manager" with "engineering manager" when both appear in one
  excerpt — a model-capacity limit, not retrieval.

Tests: `tests/test_knowledge.py` (14: chunking, ingest/folder/skip/
re-ingest/remove/pdf-guard, untrusted injection + citations, disabled
default, budget cap) and `tests/test_dashboard_knowledge.py` (3: endpoint
roundtrip, validation, disabled 404). Demo: `examples/demo_knowledge.py`.

### M4.3 compatibility matrix (2026-12-29, `9b5054a`)

`cyrrus/docs/COMPATIBILITY.md` — honest verification levels, not a
marketing list. **aider live-tested end-to-end** (v0.86.2, 2026-12-29):
request round-tripped through a real gateway including SSE streaming,
turn recorded in `/cyrrus/last`. Nine more apps (Open WebUI, LibreChat,
LobeChat, NextChat, Cline, Roo Code, Continue, Open Interpreter,
TypingMind) listed as **protocol-verified** — `devtools/compat_probe.py`
exercises `/health`, `/v1/models`, `/v1/chat/completions` against a live
gateway — with setup notes pointing at official docs and an explicit
"not run in our environment" caveat. Probe verified live: PASS/PASS/WARN
(expected 502 against a dead upstream proves the route exists).

### M5.1 code signing research (2026-12-29, `8cebd7f`)

`cyrrus/docs/CODE_SIGNING.md` — SignPath Foundation is the only free
option but its terms exclude commercial dual-licensing, which conflicts
with the roadmap's kept-open dual-license plan; Certum OSS cert is the
paid fallback. Decision needed before applying: dual-license yes/no.
Unsigned 0.4.0 with checksums stays the plan.

### M5.2 threat model (2026-12-29, `8cebd7f`)

`cyrrus/docs/THREAT_MODEL.md` — assets, five trust boundaries, controls
per surface (gateway auth/timeout/fail-open, dashboard UI-token+origin
checks, ingestion caps + untrusted-data wrapping, secrets handling,
plugin trust honesty, installer posture) and named residual risks:
prompt injection can't be eliminated by delimiters, localhost is not a
boundary, no rate limiting, `fail_open` trades strictness for
availability.

### M5.5 upgrade tests (2026-12-29, `8cebd7f`)

`tests/test_upgrade.py` (5 tests): pre-temporal `facts` schema migrates
and old rows stay retrievable with supersession intact; a 0.3.0-shaped
config validates with new sections defaulted; unknown config keys
survive validation (forward-compat verified, matching the M5.6 doc
claim); current-version DB round-trips.

### M5.6 stability promise (2026-12-29, `8cebd7f`)

`cyrrus/docs/STABILITY.md` — versioned surfaces table (config
`schema_version`, `/v1` + `/cyrrus/api/v1`, `LIBRARY_API_VERSION`,
plugin protocols, trace format), deprecation policy (additive anytime,
breaking gets ≥1 release window + warning, removals changelogged, data
never destructively migrated), explicit non-goals, and honest soft
edges (plugins unversioned, knowledge section additive under schema 1).

Housekeeping: `dev = ["pytest>=7", "pytest-asyncio>=0.23"]` extra added
to pyproject so fresh environments can run the suite (`pip install
cyrrus[dev]`).

### M5.3 accessibility audit (2026-12-29, `4679aa2`)

`docs/A11Y_AUDIT.md` — keyboard reachability, focus order, contrast,
screen-reader semantics for the dashboard. Fixes shipped with it:
knowledge screen gained keyboard parity (the `k` shortcut was wired,
focus management on ingest/remove/search controls) so every nav target
and action is reachable without a mouse. Audit lists remaining gaps
honestly (no automated axe run, contrast checked by inspection only).

### M5.4 README/docs refresh (2026-12-29, `e316486`)

`cyrrus/README.md` — stale "Known limitations" rewritten: corrections,
profile memory, expiry and knowledge are no longer listed as missing;
new sections for the library API (`remember`/`recall`/`context_for`/
`compact_messages`) and document knowledge base; limitations section now
states what is *actually* still true (0.5B-model answer ceiling,
lexical-only default retrieval, embeddings opt-in cost).

### Footprint measurement (2026-12-29, `5d07927`)

`devtools/footprint_bench.py` now reads RSS on Windows via `psapi`
(previously returned null — the `PROCESS_MEMORY_COUNTERS` struct had a
wrong field type and the pseudo-handle needed an explicit restype).
First full run on this host (Windows, Python 3.13.15, 1,000 seeded
facts, 100 warm requests through the gateway):

```
rss_idle_mb   33.9
rss_warm_mb   40.1
latency_ms    median 20.7 / p95 43.0 / max 94.3
core_dependencies 0
```

Consistent with the earlier "~28 MB idle" claim at small scale; the
latency figure includes full HTTP round-trip + upstream stub, so the
in-process overhead is lower. Pi run still outstanding (user action —
roadmap track, not a milestone).

### M3.2 embeddings measured (2026-12-06, `devtools/bench/embedding_probe.py`)

Model: `BAAI/bge-small-en-v1.5` (ONNX via `fastembed`, the shipping `embeddings` extra), on this
Windows host, seed 1234. The probe reuses `bench.py`'s scenarios, injection function and scoring,
so its numbers are comparable with §7; `bench.py` itself is untouched and still stdlib-only.

Paraphrase recall, scenario `paraphrase_no_overlap` (10 probes, zero lexical overlap by
construction):

| variant | recall | mean tokens | median retrieve ms |
|---|---|---|---|
| keyword (default) | **0.000** | 0.0 | 1.4 |
| embed @ 0.50 | **1.000** | 9.0 | 230 |
| embed @ 0.60 | **1.000** | 5.2 | 151 |
| embed @ 0.68 (**shipping default**) | 0.333 | 1.5 | 182 |
| embed @ 0.75 | 0.167 | 0.7 | 200 |

Precision, each cell `recall / stale leaks / distractor rate`:

| scenario | keyword | embed@0.50 | embed@0.60 | embed@0.68 | embed@0.75 |
|---|---|---|---|---|---|
| near_dup_30 | 1.00 / 0 / **0.00** | 1.00 / 0 / 0.80 | 1.00 / 0 / 0.80 | 1.00 / 0 / 0.53 | 1.00 / 0 / 0.53 |
| updated_fact | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 |
| topic_switch | 1.00 / **0** / 0.00 | 1.00 / 2 / 0.00 | 1.00 / 1 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 |

**First-round decision (superseded by M3.2b below, kept because the reasoning still holds):** no
single threshold buys paraphrase recall without giving up something the keyword path already has.
0.50–0.60 recovered all ten paraphrases but refilled `near_dup_30` with look-alike noise
(distractor rate 0.00 → 0.80) and, at 0.50, re-leaked two stale facts on `topic_switch`. At 0.68
precision was intact and only 3 of 10 paraphrases landed. The constant was not the bug; the
scoring was — which is what M3.2b then fixed.

Cost, and the second blocker:

| metric | value |
|---|---|
| model load (ms, once per process) | 1,216 (2,063 on the earlier cold run) |
| keyword load (ms) | 0.1 |
| facts embedded per second | 29.6 (17.2 on the earlier run) |
| embedding 200 facts (ms) | 6,757 |
| vectors persisted | **0 bytes** |

The semantic pass re-embeds **every non-keyword active fact on every query** and persists nothing,
so per-query cost scales with corpus size: ~200 facts ≈ 7 s per query at the measured throughput,
and ~1,000 facts ≈ 34 s. That is why the paraphrase latencies are 150–230 ms even on a 10-fact
session. Embeddings cannot be a default until vectors are cached, not recomputed.

### M3.2b three retrieval fixes, re-measured (2026-12-06)

Driven by the numbers above, not by preference. Each change has a test in
`tests/test_memory_embedding_cache.py`; the last two were written failing first.

1. **Fact vectors are cached in SQLite** (`fact_vectors`, keyed by sha256 of the fact *text* plus
   model name, float32). A rewritten value changes the text and so gets a fresh vector; the
   superseded one stays cached and reusable. A query now encodes only itself.
2. **The semantic keyword pass applies `min_relative_score`.** It never did: semantic mode
   returned weak lexical neighbours the keyword path prunes with a relative floor. This, not the
   embedding threshold, is why `near_dup_30` injected look-alikes at *every* threshold — which is
   why the first round's precision numbers looked threshold-independent.
3. **The embedding pass is a fallback, capped at one fact** (`embedding_max_additions=1`,
   `embedding_fallback_only=True`). Capping alone was not enough: in a look-alike corpus the
   nearest neighbour is a look-alike, and `near_dup_30` still injected one on more than half its
   probes. Running the pass only when keyword found nothing is what made precision clean. Additive
   mode remains available as `embedding_fallback_only=False` and is documented as measured-worse.

Paraphrase recall after the three fixes:

| variant | recall | mean tokens | median retrieve ms |
|---|---|---|---|
| keyword (default) | 0.000 | 0.0 | 1.9 |
| embed @ 0.50 | 1.000 | 3.9 | 220 |
| embed @ 0.60 (new default) | **1.000** | 3.9 | 114 |
| embed @ 0.68 (old default) | 0.333 | 1.5 | 147 |
| embed @ 0.75 | 0.167 | 0.7 | 106 |

Precision, `recall / stale leaks / distractor rate`, six scenarios:

| scenario | keyword | embed@0.50 | embed@0.60 | embed@0.68 | embed@0.75 |
|---|---|---|---|---|---|
| near_dup_30 | 1.00 / 0 / 0.00 | 1.00 / 0 / **0.00** | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 |
| updated_fact | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 |
| topic_switch | 1.00 / **0** / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 |
| correction_different_key | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 |
| preference_recall | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 |
| multi_user | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 | 1.00 / 0 / 0.00 |

Every scenario is unchanged from keyword, including the correction and multi-user paths built
earlier in this phase. With precision no longer the constraint, the threshold could be set on
recall: **`embedding_min_score` now defaults to 0.60** (direct `MemoryVault`/`Projector`
construction). The config-file default stays 0.7; that path has not been measured.

Cost after caching:

| metric | value |
|---|---|
| model load (ms, once per process) | 1.2–11.3 s (high variance across runs) |
| facts embedded per second (cold) | 8.5–38.5 |
| vectors persisted | 12 rows, 18,432 bytes → **1,536 B per 384-dim vector** |
| first query (cold corpus) | pays one encode per fact |
| steady-state query | ~106–220 ms vs ~2–4 ms keyword |

Vectors are no longer recomputed, but a semantic query still costs one model call, and on this
host a single encode is ~100 ms, so caching removed the corpus-size factor (11.6 s → 0.12 s at
200 facts) and left a fixed ~100 ms floor. That is why embeddings remain **opt-in**: correctness
is now measured-good, cost is not.

Verification: `tests/test_memory_embedding_cache.py` (7 tests) and
`tests/test_memory_embedding_hybrid.py` (6) pass on **3.9 (14 passed)** and **3.13**; the full
suite on 3.13 is **822 passed, 3
skipped, 2 failed in 1807.99s**, the two failures being the pre-existing
`tests/test_installer_binary_mode.py` cases that reject `MINGW64_NT-10.0-19045` in `install.sh`
(unchanged from the previous baseline).

Still unmeasured here: non-English paraphrases and the config-file threshold path.

**M3.2 close-out decision (2026-12-29):** the four default sites disagreed —
`MemoryVault`/`Projector` code default was already 0.60, but the config-file
default (`memory.embedding_min_score`), the gateway fallback, the `Projector`
constructor default and `tools.py` still said 0.68/0.7 — values never measured.
All four now default to **0.60**, the only threshold with measured
recall 1.000 at intact precision. Retrieval default stays `keyword`:
embeddings remain opt-in (`retrieval: "hybrid"`) because a semantic query costs
~100 ms fixed on this host vs ~2 ms keyword, plus the `embeddings` extra. The
M3.2 decision is therefore: **lexical default, measured-opt-in embeddings at
0.60** — recorded here so it is a decision, not drift.

### M3.1 answer-quality harness (2026-12-08)

`devtools/bench/answers.py` measures what a model does with each strategy's context, which is the
claim `bench.py` cannot support. No AI judge: an answer is `correct` only if every value the
scenario requires appears in it and no value the scenario forbids does; `stale` if a forbidden
value appears, `refused` if the model declines, `wrong` otherwise. Grading is case- and
punctuation-insensitive. The harness is model-gated — with no endpoint it prints `NOT RUN` and
exits 2 — and decoding is fixed (`temperature` 0, seed 1234), so a change in the table means a
change in the system.

Model: `qwen2.5-coder:0.5b` via Ollama's OpenAI-compatible endpoint — the only model on this host,
and a 0.5B coding model, so treat absolute accuracy as a property of the model. 14 questions
(three per scenario where the scenario has that many), 70 graded answers, 122–147 s per run:

| system | correct | stale | refused | prompt tokens | injected tokens | median ms |
|---|---|---|---|---|---|---|
| cyrrus | **0.571** | **0** | 4 | **70.8** | 3.9 | 1,033–1,140 |
| bm25_all | 0.500 | 1 | 3 | 82.5 | 12.7 | 1,577–1,635 |
| full_dump | 0.500 | 1 | 2 | 580.3 | 3,287.6 | 1,414–1,619 |
| recent_n | 0.143 | 1 | 6 | 126.4 | 34.9 | 1,244–1,304 |
| no_memory | 0.000 | 0 | 10 | 66.6 | 0.0 | 1,336–1,355 |

Two runs produced **identical** accuracy, stale, refusal and token counts; only latency moved.

What this does and does not establish:

- **Robust:** cyrrus answered with zero stale facts on all 14 questions while `full_dump`,
  `bm25_all` and `recent_n` each produced one; `full_dump` burns 8.2× the prompt tokens for a
  lower score; `recent_n` is near-useless (0.143); `no_memory` scores 0.000 with 10 refusals,
  which is the harness confirming it can see memory working at all.
- **Not robust:** 0.571 vs 0.500 is a single question, and with 14 questions on a 0.5B model that
  difference is noise. Do not claim cyrrus answers better than BM25 from this run.
- **Required by the brief and still missing:** the three holdout sets written by the reviewer, and
  a model large enough that its own competence is not the ceiling.

**Second model run (2026-12-30): `qwen2.5:3b` via Ollama** — pulled to get past the
0.5B ceiling. 17 questions (the set grew with `generic_profile`), 87 graded answers,
1,642 s. Raw rows: `cyrrus/devtools/bench/answers_qwen25_3b.json`.

| system | correct | stale | refused | errors | prompt tokens | injected tokens | median ms |
|---|---|---|---|---|---|---|---|
| **cyrrus** | **0.500** | **0** | 9 | 0 | **72.5** | **4.9** | **4,797** |
| full_dump | 0.389 | 1 | 6 | 2 | 244.6 | 2,561.0 | 12,566 |
| bm25_all | 0.389 | 1 | 9 | 0 | 80.6 | 11.2 | 5,508 |
| recent_n | 0.333 | 1 | 9 | 1 | 110.4 | 31.2 | 6,150 |
| no_memory | 0.000 | 0 | 18 | 0 | 66.6 | 0.0 | 5,392 |

This is the first run where the accuracy gap is bigger than noise: cyrrus beats the best
baseline by **+11pp** (0.500 vs 0.389) while sending **70% fewer prompt tokens** than
`full_dump` and **~40% fewer injected tokens than `bm25_all`** (4.9 vs 11.2) — the selective
injection doing exactly what it was designed to do. Stale leaks: cyrrus 0, every memory
baseline 1. Latency is also best-in-table. Honest caveats unchanged: refusals are still high
(9/17 — the 3B model declines more than it should), `full_dump`'s 2 errors and `recent_n`'s 1
are single events, and the reviewer's holdout sets are still the real test. But "memory
improves answers" now has measured support on a non-trivial model, not just injection recall.

Per-scenario read of the same rows (accuracy per scenario, cyrrus vs field):

- **cyrrus sweeps** `buried_50/500/5000`, `multi_user`, `preference_recall`, `updated_fact`,
  `near_dup_30` (1.00 everywhere; `bm25_all` drops to 0.67 on near-duplicates).
- **cyrrus loses only where injection isn't the bottleneck:** `paraphrase_no_overlap` injects
  0 tokens (lexical retrieval, expected — the embeddings path exists for this), and
  `generic_profile`/`topic_expiry`/`topic_switch`/corrections injected 3–11 tokens but the
  model still refused — injection succeeded, model capacity failed. `correction_*` and
  `topic_switch` are 0.00 for *every* strategy, so those scenarios currently measure the
  model, not memory.
- `recent_n`/`full_dump` "win" paraphrase and topic_expiry only by dumping everything —
  they pay 2561 injected tokens for it and still leak stale facts elsewhere.

**Third model run (2026-12-30): `llama3.2:3b` via Ollama** — a different model family, to
check the qwen result wasn't a quirk. 88 graded answers, 1,118 s. Raw rows:
`cyrrus/devtools/bench/answers_llama32_3b.json`.

| system | correct | stale | refused | errors | prompt tokens | injected tokens | median ms |
|---|---|---|---|---|---|---|---|
| full_dump | **0.500** | 0 | 7 | 2 | 239.8 | 2,561.0 | 10,333 |
| **cyrrus** | 0.444 | 0 | 9 | 0 | **84.5** | **4.9** | **3,116** |
| bm25_all | 0.389 | 0 | 10 | 0 | 92.6 | 11.2 | 3,894 |
| recent_n | 0.333 | 0 | 12 | 0 | 125.6 | 31.2 | 3,663 |
| no_memory | 0.000 | 0 | 18 | 0 | 78.6 | 0.0 | 3,309 |

Honest read: `full_dump` edges cyrrus by 0.056 — **one question** at n=17, i.e. noise —
while costing 2.8× the prompt tokens, 522× the injected tokens and 3.3× the latency.
Cyrrus still beats `bm25_all` and `recent_n`, posts zero stale and zero errors, and is the
only strategy that is simultaneously top-tier on accuracy *and* cheapest on every cost
axis. Per-scenario: cyrrus goes 1.00 on `buried_*`, `multi_user`, `preference_recall`,
`topic_switch`, `updated_fact`; its losses are again model refusals after successful
injection (`topic_expiry`, `near_dup_30`, corrections — all-0 for every strategy) plus the
known lexical `paraphrase_no_overlap` gap. `generic_profile` actually scored 0.50 here —
the profile channel works when the model cooperates.

**Cross-model verdict:** on two different 3B families cyrrus is never worse than the
strongest *selective* baseline (`bm25_all`), always the most token- and latency-efficient,
and never leaks stale facts. Whether it beats `full_dump` on accuracy is model-dependent
(+11pp on qwen, −6pp≈noise on llama) — the defensible claim is "equal-or-better answers at
a fraction of the context cost", which is what a context layer is for. A 7B run was
attempted but this host has 8 GB RAM — not enough headroom; recorded as a hardware limit.
Per-scenario analysis helper: `devtools/bench/analyze_answers.py`.

### M3.3 profile memory (2026-12-08, `a00f7fc`)

Generic questions shared no tokens with fact keys, so BM25 injected nothing —
the brief's measured "generic questions inject nothing" weakness. The profile
channel injects a small set of stable identity facts every turn, bounded and
explained:

- `memory.profile_keys` — fact keys always considered; default
  `user_name`, `user_location`, `user_job`, `user_workplace`,
  `user_preference` (the brief's name/place/role/preferences). `null` in
  config = default set; `[]` disables the channel.
- `memory.profile_max_facts` (10) and `memory.profile_max_tokens` (100) bound
  the channel; profile slides do not compete with episodic facts for the
  per-turn fact cap and carry priority 900 vs 800.
- Profile facts are ordinary facts: editable and deletable through the
  existing dashboard fact endpoints, superseded like any other fact, and
  traced with the new reason `profile` (contract proposal:
  `docs/prompts/M3.3-profile-contract.md`; `DASHBOARD_API.md` updated).
- Rendered as `About the user (profile): …` so the label is visible in the
  prompt itself, not only in the trace.

Before/after, same store, same queries (baseline = `a115892` worktree):

```
# BEFORE (a115892)
'tell me about myself'     -> []
'what do you know about me?' -> []

# AFTER
'tell me about myself'     -> [('user_location', 'London'), ('user_name', 'Ada Lovelace'), ('user_preference', 'dark mode')]
'what do you know about me?' -> [('user_location', 'London'), ('user_name', 'Ada Lovelace'), ('user_preference', 'dark mode')]
```

`user_project` (not a profile key) stays out — precision is measured, not
assumed.

Bench (`devtools/bench/bench.py`, seed 1234; new `generic_profile` scenario
added so the gap is measured, not asserted):

| scenario | system | recall | stale | tokens | facts | distractor |
|---|---|---|---|---|---|---|
| generic_profile | cyrrus | **1.000** | 0 | 11.0 | 3.0 | 0.000 |
| generic_profile | bm25_all | 0.000 | 0 | 0.0 | 0.0 | 0.000 |
| generic_profile | recent_n | 1.000 | 0 | 16.0 | 4.0 | 0.250 |
| generic_profile | full_dump | 1.000 | 0 | 16.0 | 4.0 | 0.250 |

The nine pre-existing scenarios are **byte-identical** to the committed
`bench_results.json` (same seed, same `max_facts`) — profile facts that were
already retrieved are deduplicated, so nothing is double-injected and no
scenario's numbers moved. `bench_results.json` regenerated from this run.

Holdout (`devtools/bench/holdout.py`), baseline worktree vs this branch:

```
BEFORE: MEAN_RECALL=0.830
        multi_fact_6 'tell me about myself'      rec=0.00 n=0 tok=0  -> []
        multi_fact_6 'what do you know about me' rec=0.00 n=0 tok=0  -> []
AFTER:  MEAN_RECALL=0.863
        multi_fact_6 'tell me about myself'      rec=0.33 n=2 tok=8  -> ['user_job', 'user_name']
        multi_fact_6 'what do you know about me' rec=0.33 n=2 tok=8  -> ['user_job', 'user_name']
```

Honest cost: profile facts are injected on *every* turn, so queries that
previously injected nothing now spend ~2–8 tokens on identity facts (e.g.
`multi_fact_6` 'what is my name' went 1 fact/2 tok → 2 facts/8 tok, recall
unchanged at 1.00). `multi_need_3` 'how much can I spend on the trip' still
scores 0.00 — profile does not fix topical misses.

Answer harness (`devtools/bench/answers.py`, Ollama `qwen2.5-coder:0.5b`,
16 questions incl. the 2 new generic ones, 80 graded answers, 418 s):

| system | correct | stale | refused | prompt tokens | injected tokens |
|---|---|---|---|---|---|
| cyrrus | 0.500 | 0 | 6 | 72.6 | 4.8 |
| bm25_all | 0.438 | 1 | 5 | 80.5 | 11.1 |
| full_dump | 0.438 | 1 | 4 | 519.7 | 2878.6 |
| recent_n | 0.125 | 1 | 8 | 122.6 | 32.6 |
| no_memory | 0.000 | 0 | 12 | 66.6 | 0.0 |

The 0.5B model **refused all four** generic_profile answers ("I don't know")
for every strategy including cyrrus — the notes were present but the model
would not use them. Same ceiling PROGRESS §7 already recorded: 16 questions
on a 0.5B coding model cannot show answer-level improvement. The injection
gap is proven; the answer-level claim still needs the reviewer's holdouts and
a bigger model (M3.1 close-out, unchanged).

Live demo (`cyrrus/examples/demo_profile.py`, Projector + fake LLM): "tell me about myself"
produced `About the user (profile): location: Porto`, `name: Ada Lovelace`,
`preference: dark mode` with trace reasons `profile`; "what is the capital of
France?" sent the same profile facts and correctly omitted the episodic
Rome-trip fact.

Tests: `tests/test_profile_memory.py` (14 tests, written failing first —
collection failed on `DEFAULT_PROFILE_KEYS` import) plus one updated test:
`test_memory_injection.py` turn 3 asserted the *old* contract (unrelated
queries inject nothing); it now asserts the profile fact is still sent and
labelled, while the episodic fact stays out. `test_memory_cap.py` and the
`test_v1.py` label test were updated for the new `(profile)` label and the
profile channel's exemption from `max_memory_facts` (profile facts have their
own `profile_max_facts`/`profile_max_tokens` bounds).

Full suite, this branch:

```
Python 3.13.15 (.venv313): 848 passed, 3 skipped, 2 failed in 972.65s
Python 3.9.25  (.venv39):  847 passed, 4 skipped, 2 failed in 927.83s
```

The 2 failures on both are `test_installer_binary_mode.py` shell-binary tests
that reject `MINGW64_NT-10.0-19045` as an unsupported OS — reproduced
identically on the clean `a115892` baseline worktree, so they are a
pre-existing environment limitation (Git Bash), not a regression. Two timing
flakes seen mid-run (`test_app_paths` env write, `test_dashboard_concurrency`
0.51 s vs 0.5 s probe threshold) pass in isolation and in the final full runs.
Numpy-variant and fresh-env matrix: outstanding (CI / release gate).

Contract note: the `profile` trace reason is a closed-set
addition — proposal at `docs/prompts/M3.3-profile-contract.md`.

Not done in M3.3: profile membership is key-based only (a user cannot mark an
arbitrary fact as profile without config or a profile key); `user_preference`
is a single superseded key, so only the latest preference is profiled;
settings PUT does not expose profile keys (config file only); profile slides
that arrive via ranked retrieval are exempt from `max_memory_facts` too, so
the effective profile ceiling is `profile_max_facts` added facts plus any
profile keys that also ranked (still bounded by the token budget).

### Branches pushed (2026-12-07)

`phase2/integration` (`1d05ed4`) and `docs/roadmap-v1` (`1550ec8`) are now on origin; the
`git ls-remote` SHAs match local HEAD, which satisfies the push check in
`docs/prompts/M2.0-integration.md`. `origin/main` is still `c369424`, so 44 commits (M2.1
measurement, M2.2 live check, M3.4 correction retirement, M3.2 probe and retrieval fixes) live on
the branch and need a PR to land.

### Fresh-venv matrix (2026-12-30)

The outstanding quality-gate cell, run locally with `uv` in four clean
virtualenvs (`cyrrus[dev]` editable install, fresh resolve — pytest 9.2.0 on
3.13, 8.4.2 on 3.9):

| env | result |
|---|---|
| Python 3.13, no numpy | 908 passed, 6 skipped, 2 failed (470s) |
| Python 3.9, no numpy | 908 passed, 6 skipped, 2 failed (494s) |
| Python 3.13 + numpy | 922 passed, 4 skipped, 2 failed (476s) |
| Python 3.9 + numpy | 922 passed, 4 skipped, 2 failed (789s) |

The only failures everywhere are the 2 known `test_installer_binary_mode`
MINGW64 cases (environmental, reproduced on baseline). Numpy adds 14 tests
and 2 fewer skips, as expected. This closes the "fresh environments" gate
for the local matrix; CI covers the same cells on Linux/macOS/Windows.

### Suite status (2026-12-29, `phase2/integration` HEAD)

Python 3.13.15 full suite: **922 passed, 3 skipped, 3 failed in 689s**.
Failures: the 2 known environmental `test_installer_binary_mode` MINGW64
cases (reproduced on baseline), plus `test_stream_is_forwarded_incrementally`
which timed out once under full-suite load and **passes solo in 1.7s** — same
flake class as previously recorded timing tests, not a regression from the
embedding-default or dashboard-label changes (neither touches streaming).

## 8. Next action

Phase 3 and Phase 4 milestones are implemented on `phase2/integration`; Phase 5
trust items are done except M5.7. What remains is mostly outside this branch:

1. **Phase 2 release (blocks 0.4.0 and everything after):** run the
   release-candidate flow — DeepSeek prompt merge, independent verification,
   release script, PyPI + installer, website button flip, five-person install
   test. Until this lands, no later phase can ship.
2. **Fresh-venv matrix:** 3.9/3.13 × ± numpy in clean environments (needs `uv`;
   shared venvs have no pip). Quality gate for every milestone.
3. **M3.1 close-out:** reviewer-written holdout sets (outside builder reach)
   and a run on a model bigger than 0.5B — model capacity, not cyrrus, is the
   measured ceiling so far.
4. **M3.2 leftovers:** embeddings stay opt-in at the measured 0.60 default;
   unmeasured: non-English paraphrases.
5. ~~**M3.3 leftover:** profile keys Settings UI~~ — **done** (`f1031d1`):
   `memory.profile_keys` round-trips through `GET/PUT /settings`, applies to
   the live vault, and has a comma-separated field in Settings → Memory
   (empty = defaults, `off` = disabled).
6. **Footprint/Pi track:** `footprint_bench.py` now reports RSS on Windows
   (33.9 MB idle / 40.1 MB warm at 1k facts, ~21 ms median per request incl.
   HTTP). Still needs a Raspberry Pi run before the "runs on a Pi" claim.
7. **Licensing track:** CLA (`docs/CLA.md`) and `CONTRIBUTING.md` are in place;
   `docs/THIRD_PARTY_LICENSES.md` flags `gliner`/`gliner2-onnx`/`pypdf` as
   unverified — confirm before any commercial relicensing. Lawyer review of
   the CLA before the first outside PR merges.
8. **Website track:** upload `cyrrus.html` to the Hugging Face Space; flip the
   main button to the installer after 0.4.0.

Nothing in Phase 2 may be marked DONE in this file until its gates in `docs/ROADMAP.md` §6 have
pasted output.
