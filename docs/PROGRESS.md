# Cyrrus Progress

**Rule of this file:** an item is DONE only with a commit hash and output pasted from a real run
in the session that closed it. Everything else is one of: `BUILT` (exists, unverified),
`IN PROGRESS`, `NOT STARTED`, or `NOT RUN`. No reconstruction, no remembered numbers.

**Last verified:** 2026-12-06.

---

## 1. Snapshot

| Fact | Verified value | How it was checked |
|---|---|---|
| Repository root | `C:/Users/DELL/Downloads/cyrrus` | `git worktree list` |
| Working checkout | **detached HEAD at `7b0ef35`** (`docs: draft install guide`) | `git status -sb` → `## HEAD (no branch)` |
| `main` | `5a0ae2b` — 3 commits ahead of the working checkout | `git log --oneline -3 main` |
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
| M2.1 Dashboard API | **BUILT**, unreviewed | `dashboard-api@ded90cd`; ⚠ contains +1,714 engine lines → needs split before it can pass gate 3 |
| M2.2 Dashboard UI | **BUILT**, fails "real backend" requirement | `dashboard-ui@21d7944`; `app.js` falls back to `mock/*.json` on failure; blocking path bug not yet reproduced in this session |
| M2.3 App shell + installer | **BUILT**, unmerged | `app-shell@b01dbbb`; carries duplicate backend; `--smoke` coverage of served assets not verified |
| M2.0 Integration spine | **NOT STARTED** | new milestone, `docs/ROADMAP.md` §5 Phase 2 |
| M2.4 Release 0.4.0 | **NOT STARTED** | blocked on M2.0–M2.3 and the 0.3.0 changelog backfill |
| Phase 3 (M3.1–M3.7) | **NOT STARTED** | `bench.py` measures injection only; no answer-accuracy harness exists |

---

## 5. Defect and drift register

| ID | Defect | Impact | Fixed by |
|---|---|---|---|
| D1 | Three parallel forks; `app-shell` re-implements the dashboard backend | Merging as-is duplicates code and conflicts gateway routing | M2.0 |
| D2 | Engine changes (+1,714 lines) hidden in a dashboard branch | Engine quality gate skipped; scope rule broken | M2.1 split |
| D3 | UI silently falls back to `mock/*.json` | Dashboard looks healthy while the API is broken; "verified against mocks" | M2.2 |
| D4 | `main` still says `0.3.0b6`; no 0.3.0 changelog entry | 0.4.0 would ship from version-lying metadata | M2.4 |
| D5 | `INSTALL.md` + root README tell users to `pip install --pre` | Wrong advice now that 0.3.0 is latest stable | M2.4 |
| D6 | Working repository on detached HEAD, 16 linked worktrees, 8 in-repo `.venv*` dirs | Merges can be cut from a stale tree; fresh-environment tests polluted | §8 of ROADMAP (policy); maintainer housekeeping |

---

## 6. Evidence debt (explicitly NOT RUN)

| Check | Status |
|---|---|
| Full suite on 3.9 and 3.13, fresh envs, ± numpy, on any Phase 2 branch | **NOT RUN** (this session was planning/authoring only) |
| Live gateway + dashboard exercised against the real backend | **NOT RUN** |
| Installer silent install → `--smoke` → silent uninstall | **NOT RUN** |
| Wheel/sdist contents proof | **NOT RUN** |
| Download links and SHA-256 sums after release | **NOT RUN** |
| Five-person install test | **NOT RUN** |
| Answer-quality benchmark (no memory / dump / recent-N / BM25 / Cyrrus) | **NOT RUN** — harness does not exist |
| `docker.yml` on `main` | **ABSENT**, not a failure |

---

## 7. Next action

Cut and run **M2.0** (`docs/prompts/M2.0-integration.md`), then re-verify M2.1 as two branches.
Nothing in Phase 2 may be marked DONE in this file until its gates in `docs/ROADMAP.md` §6 have
pasted output.
