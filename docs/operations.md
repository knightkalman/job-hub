# Job Hub Vienna — Operations & Launch Runbook

## 1. Workflow Overview

| Workflow | Schedule (UTC) | Purpose |
| --- | --- | --- |
| `.github/workflows/pages.yml` | On push to `main` | Deploys static `public/` site to GitHub Pages |
| `.github/workflows/job-hub-collect.yml` | `17 5,16 * * *` (twice daily) | Runs Channel 1 (`job_boards`), Channel 2 (`clubs`), Channel 3 (`adverts` + `jobs/submissions/`), verification gates, dedupe, optional Step 5 enrichment, atomic publish (commits & redeploys Pages only on changes or 72h heartbeat; 14-day state retention) |
| `.github/workflows/job-hub-search-sweep.yml` | `43 6 * * *` (daily) | Short-circuits cleanly when no search API secrets are set; otherwise runs budgeted Channel 4 (`search_engine`) discovery sweep sharing state with `job-hub-collect.yml` |
| `.github/workflows/validate-submissions.yml` | On PR & push to `main` | Validates schemas, source registries, club directory, GDPR PII rules, and all unit tests |

## 2. Optional API Secrets Matrix (Phased Launch)

- **Phase A (Zero secrets — active immediately):** Runs public ATS/career-page clubs, WordPress hiring feeds, Arbeitnow public JSON API, JobsInVienna/ViennaJobs boards, and community PR submissions.
- **Phase B (Free-tier job boards):** Add repository secrets in *Settings → Secrets and variables → Actions*:
  - `ADZUNA_APP_ID` & `ADZUNA_APP_KEY` ([developer.adzuna.com](https://developer.adzuna.com/))
  - `JOOBLE_API_KEY` ([jooble.org/api/about](https://jooble.org/api/about))
- **Phase C (Full Austrian portal + open web coverage):**
  - `SERPAPI_API_KEY` — powers Google Jobs Vienna (`karriere.at`, `stepstone.at`, `indeed.at`, `hokify.at`, `ams.at`) and optional web sweeps
  - `BRAVE_SEARCH_API_KEY` — powers Channel 4 Brave Search sweeps
  - Or `GOOGLE_CSE_API_KEY` + `GOOGLE_CSE_ID` / `TAVILY_API_KEY`
- **Phase D (Optional Antigravity enrichment & verification):**
  - `ANTIGRAVITY_API_KEY` (or `GEMINI_API_KEY` / `GOOGLE_API_KEY`) — enables `jobs/enricher.py` with `enabled_tools=[]` and `policy.deny_all()`.

Unconfigured secrets never crash the pipeline: affected sources report `skipped_unconfigured` cleanly in `GITHUB_STEP_SUMMARY`.

## 3. Manual Operations

- **Local validation:**
  ```bash
  python3 -m jobs.validate_submissions
  python3 -m unittest discover -s tests -v
  ```
- **Local dry-run collection (no push):**
  ```bash
  python3 -m jobs.pipeline --mode core --state .job-hub-state/candidates.json --output public/jobs/jobs.json --run-id local-test --publish
  ```
- **Manual GitHub Actions rerun:** Trigger `workflow_dispatch` on *Collect Vienna English fitness jobs (core)* or *Search-engine discovery sweep* in the repository Actions tab.

## 4. Adding or Disabling a Source

1. Edit the appropriate registry (`jobs/sources_boards.json`, `jobs/sources_clubs.json`, `jobs/sources_adverts.json`, or `jobs/sources_search.json`).
2. Record `robots_checked_date`, `terms_url`, and `terms_notes`. Keep anti-bot-gated or login-walled sites `enabled: false`.
3. Update `public/clubs/clubs.json` if adding a club or portal for users to browse directly.
4. Run `python3 -m jobs.validate_submissions && python3 -m unittest discover -s tests -v` and open a PR.

## 5. GDPR / Employer Takedown Procedure

1. Remove the offending item immediately from `public/jobs/jobs.json` (if present).
2. Add its `item_id` (64-char SHA-256) to `blocked_item_ids` or its URL to `blocked_urls` in `jobs/takedown_blocklist.json`.
3. Commit and push to `main`. Every future pipeline and publisher run enforces the blocklist automatically.

## 6. Rollback Procedure

If an automated bot commit introduces an unwanted feed change:
```bash
git revert <bot-commit-sha>
git push origin main
```
Pushing the revert automatically triggers `.github/workflows/pages.yml` to redeploy the last known-good `public/jobs/jobs.json`.

## 7. Failure Handling

- **Partial failure:** If at least one active source succeeds, the pipeline publishes all healthy sources, records the failure in `source_results` and `GITHUB_STEP_SUMMARY`, and surfaces a subtle partial-run banner in `/jobs/`.
- **Total failure:** If zero active configured sources succeed, the pipeline exits `1` and leaves the previous `public/jobs/jobs.json` completely untouched.
