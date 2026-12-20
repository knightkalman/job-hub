# Step 7: GitHub Actions Automation, Operations & Launch

## Goal

Automate scheduled multi-channel job collection, strict verification, state persistence, atomic `public/jobs/jobs.json` publication, and GitHub Pages deployment — with least-privilege permissions, failure visibility, GDPR takedown procedures, and a safe phased launch.

## Prerequisite

Complete Steps 1–6 (Step 5 optional at launch). Verify the test suite passes locally (`python3 -m unittest discover -s tests -v`).

## Agent instructions

Create the scheduled workflows under `.github/workflows/`, document secret setup and operational runbooks in `docs/operations.md` (or `README.md`), and run a dry-run via `workflow_dispatch` before enabling unattended cron schedules on `main`.

## Scope

### 1. GitHub Actions workflow topology

1. **`.github/workflows/pages.yml`** *(already scaffolded)*
   - Deploys `public/` to GitHub Pages on push to `main` and manual dispatch.
2. **`.github/workflows/job-hub-collect.yml`** *(main scheduled pipeline)*
   - Schedule: twice daily (`cron: "17 5,16 * * *"`, UTC — 06:17/07:17 and 17:17/18:17 Vienna time) plus `workflow_dispatch`.
   - Concurrency: `job-hub-collection` (outer) + `github-pages` (deploy step), `cancel-in-progress: false`.
   - Steps:
     1. Checkout `main` & set up Python 3.12.
     2. Install `requirements-ci.txt` (plus `requirements.txt` only when optional Antigravity step runs).
     3. Run full unit test suite (`python3 -m unittest discover -s tests -v`).
     4. Restore prior `.job-hub-state/candidates.json` artifact from last completed run (90-day retention).
     5. Run Channel 1 (`job_boards.py`), Channel 2 (`clubs.py`), Channel 3 (`adverts.py` + `jobs/submissions/*.json`).
     6. Run Verification Gates (`language.py`, `location.py`, `domain.py`) and `dedupe.py` + expiry sweep.
     7. Optional Step 5 (`jobs/enricher.py`) if `ANTIGRAVITY_API_KEY` or `GEMINI_API_KEY` secret is present.
     8. Run `jobs/publish_metadata.py` atomically to regenerate `public/jobs/jobs.json` (only on `success` or `partial` runs — never wipe the live feed on total failure!).
     9. Commit & push `public/jobs/jobs.json` only if changed (`github-actions[bot]`).
     10. Upload `public/` artifact & deploy GitHub Pages.
     11. Save `.job-hub-state/candidates.json` artifact (`if: always()`, 90-day retention) and emit per-source summary table to `GITHUB_STEP_SUMMARY`.
3. **`.github/workflows/job-hub-search-sweep.yml`** *(budgeted Channel 4 discovery)*
   - Schedule: daily or every 2 days (`cron: "43 6 * * *"` UTC) with strict `max_queries_per_run` budget.
   - Reuses the exact same verification gates, dedupe engine, state artifact handoff, and atomic publisher.
4. **`.github/workflows/validate-submissions.yml`** *(PR guardrail)*
   - Runs on pull requests touching `jobs/submissions/**` or `public/clubs/clubs.json` to validate schemas, HTTPS URLs, Vienna/English rules, and absence of PII before merge.

### 2. Secrets & permissions matrix

| Secret / Variable | Required? | Used By | Purpose |
| --- | --- | --- | --- |
| `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` | Recommended (free tier) | `job_boards.py` | Adzuna Austria REST API |
| `JOOBLE_API_KEY` | Recommended (free tier) | `job_boards.py` | Jooble Austria REST API |
| `SERPAPI_API_KEY` | Optional (paid/freemium) | `job_boards.py`, `search_discovery.py` | Google Jobs (`karriere.at`, `stepstone.at`, `indeed.at`, `hokify.at`, `ams.at`) |
| `BRAVE_SEARCH_API_KEY` | Optional (low-cost API) | `search_discovery.py` | General web & ATS domain sweeps |
| `GOOGLE_CSE_API_KEY` / `GOOGLE_CSE_ID` | Optional alternative | `search_discovery.py` | Google Programmable Search fallback |
| `ANTIGRAVITY_API_KEY` (or `GEMINI_API_KEY`) | Optional | `enricher.py` | Step 5 LLM verification & summaries |

Permissions: least-privilege per workflow (`contents: read` on PR validators; `actions: read`, `contents: write`, `pages: write`, `id-token: write` only on scheduled publisher workflows).

### 3. Monitoring, resilience & failure handling

- Treat **partial failures** honestly: if 1 of 10 sources fails (e.g. a studio redesigned its site), keep publishing the other 9, record the failure in `source_results` and `GITHUB_STEP_SUMMARY`, and expose a subtle non-alarming status notice in the UI footer/freshness pill.
- Treat **total failures** strictly: exit non-zero, **do not overwrite** the existing `public/jobs/jobs.json`, and retain the previous good Pages deployment.
- Track repeated per-source failures (e.g. 5 consecutive runs) and open/update a maintainer GitHub Issue or email notification so broken adapters are noticed quickly.
- Track unexpectedly empty runs (`0` English Vienna jobs when previous runs had active roles) to catch silent upstream API changes or filter regressions.

### 4. Operational runbooks

Document concise step-by-step procedures for:
- **Manual rerun**: triggering `workflow_dispatch` for collection or search sweeps.
- **Adding / disabling a source**: editing `jobs/sources_*.json`, recording `robots_checked_date` and `terms_notes`, testing locally, committing via PR.
- **GDPR / employer takedown request**: removing an item ID immediately from `public/jobs/jobs.json`, adding its canonical URL hash to `jobs/takedown_blocklist.json` so collectors skip it on future runs, committing, and verifying redeploy.
- **Rollback**: reverting the latest bot commit touching `public/jobs/jobs.json` (which automatically triggers `pages.yml` to redeploy the previous good state).

### 5. Phased launch checklist

- **Phase A (Zero secrets, immediate value):** Enable public ATS feeds, JSON-LD Vienna club/studio career pages, USI/SPORTUNION sources, compliant public community feeds, and PR submissions (`jobs/submissions/`). Verify first live English Vienna jobs appear.
- **Phase B (Free-tier APIs):** Provision `ADZUNA_APP_ID`/`ADZUNA_APP_KEY` and `JOOBLE_API_KEY`; run `workflow_dispatch` and inspect false-positive rate against `tests/` fixtures.
- **Phase C (Full-web & major Austrian board coverage):** Provision `SERPAPI_API_KEY` and/or `BRAVE_SEARCH_API_KEY` with tight `max_queries_per_run` limits; enable `job-hub-search-sweep.yml`.
- **Phase D (Optional AI verification):** After passing Step 1's Antigravity decision gate, add `ANTIGRAVITY_API_KEY`, spot-check 20+ enriched records for hidden German requirements and summary grounding, and enable Step 5.

## Acceptance criteria

- A manual `workflow_dispatch` run collects from enabled sources, passes all tests, updates `public/jobs/jobs.json` cleanly, and deploys the live site to GitHub Pages.
- Simulating a failed source preserves all other sources and flags the failure in `GITHUB_STEP_SUMMARY`.
- Simulating a total failure exits non-zero and leaves the previous `public/jobs/jobs.json` untouched.
- Zero credentials, raw PII, or private audit logs appear in git history, Pages artifacts, or workflow logs.
- Takedown blocklist and rollback procedures are tested once on a fixture item.

## Completion

This completes the Job Hub Vienna implementation plan. Future expansions — such as daily email/Telegram digests for new English Vienna fitness roles, district maps, salary benchmarks, or additional Austrian cities (Graz, Salzburg, Innsbruck) — should be scoped as separate follow-up plans after Phase C is stable.
