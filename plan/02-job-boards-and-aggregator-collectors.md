# Step 2: Channel 1 — Job Websites & Aggregator API Collectors

## Goal

Collect Vienna fitness and trainer job postings from major Austrian and international job websites using documented APIs and compliant feeds, emitting schema-valid `job_board` candidates into the shared pipeline state.

## Prerequisite

Complete [Step 1](./01-architecture-data-contracts-and-source-policy.md) so `jobs/schemas/job-item.schema.json`, `jobs/schemas/source-registry.schema.json`, and `jobs/policy.md` are in place.

## Agent instructions

Build `jobs/collectors/job_boards.py` and `jobs/sources_boards.json`. Every API credential must come solely from environment variables; if an optional provider's key is absent, log a clear `skipped_unconfigured` status rather than failing the whole collection run or printing any secret values. Keep all network requests bounded by timeouts, payload caps (5 MB), exponential backoff retries, and per-source error isolation.

## Scope

### 1. Primary API & aggregator adapters

Implement modular adapter functions inside `jobs/collectors/job_boards.py`:

1. **Adzuna Austria REST API (`adzuna_at`)**
   - Endpoint: `https://api.adzuna.com/v1/api/jobs/at/search/{page}`
   - Parameters: `app_id` (`ADZUNA_APP_ID`), `app_key` (`ADZUNA_APP_KEY`), `where=Vienna`, `what=<query>`, `results_per_page=50`, `max_days_old=30`, `sort_by=date`
   - Notes: Clean self-serve developer API with full Austria coverage and structured salary fields (`salary_min`, `salary_max`).
2. **Jooble Austria REST API (`jooble_at`)**
   - Endpoint: `POST https://jooble.org/api/{JOOBLE_API_KEY}` (note: redact key from all logs and error messages!)
   - Body: `{ "keywords": "<query>", "location": "Vienna", "page": 1 }`
   - Notes: Aggregates across Austrian job boards and regional sites; returns title, snippet, salary, company, link, and updated timestamp.
3. **Google Jobs via SerpApi (`serpapi_google_jobs_vienna`)**
   - Endpoint: `https://serpapi.com/search.json?engine=google_jobs&q=<query>&location=Vienna,+Austria&hl=en&gl=at`
   - Credential: `SERPAPI_API_KEY`
   - Value: Legally structured coverage of major Austrian portals that lack public consumer APIs (`karriere.at`, `stepstone.at`, `indeed.at`, `hokify.at`, `metajob.at`, `ams.at`, LinkedIn Jobs, direct company ATS pages).
   - Budget guardrail: Enforce a hard `max_queries_per_run` cap (e.g., 6–10 rotating queries per run) so free/low-tier monthly quotas are never exhausted.
4. **Expat & Open Feed Boards (`englishjobs_at`, `jobsinvienna`, `eures_at`, `arbeitnow`, `careerjet_at`)**
   - Audit `robots.txt` and terms of service for each portal before toggling `"enabled": true` in `jobs/sources_boards.json`.
   - Prefer official RSS/Atom feeds, public JSON APIs, or Schema.org `JobPosting` JSON-LD indexes.
   - Leave any portal with unclear terms, login walls, or anti-bot restrictions `"enabled": false` with a documented `terms_notes` reason, relying on `serpapi_google_jobs_vienna` or Step 4 search discovery instead.

### 2. English + fitness query packs

Store query packs in `jobs/sources_boards.json` (not hardcoded) and rotate across runs when query budgets apply:

- Core PT & gym: `"personal trainer"`, `"fitness trainer"`, `"fitness coach"`, `"fitness instructor"`, `"gym trainer"`
- Group & boutique: `"group fitness"`, `"pilates instructor"`, `"reformer pilates"`, `"yoga teacher"`, `"yoga instructor"`, `"barre instructor"`, `"cycling instructor"`
- Strength & functional: `"crossfit coach"`, `"hyrox"`, `"strength and conditioning"`, `"functional trainer"`, `"athletic coach"`
- Studio & wellness: `"studio host" fitness`, `"fitness studio manager"`, `"wellness coach"`, `"swimming coach"`, `"boxing coach"`

Use `"where=Vienna"` / `"location=Vienna, Austria"` and English keywords (`hl=en`). Do **not** blindly filter by keyword `"English"` in the search query itself (it pulls in ESL/language teachers and drops valid English-written ads that never write the word `"English"`). Instead, let Step 4's language detector evaluate the fetched title and snippet.

### 3. Shared HTTP & canonicalization utilities (`jobs/common.py`)

Extract reusable helpers shared by Steps 2, 3, and 4:
- Descriptive `User-Agent`: `JobHubVienna/1.0 (https://github.com/knightkalman/job-hub; compliant metadata aggregator)`
- URL canonicalizer: require `https://`, strip `utm_*`, `fbclid`, `gclid`, `mc_cid`, `mc_eid`, `ref`, `source`, reject embedded credentials, validate against allowlist or general HTTPS rules (for aggregators returning outbound apply links).
- Date normalizer (`day`, `month`, `year`, `unknown` precision preserving `posted_date_raw`).
- PII sanitizer stripping emails, phone numbers, and private addresses from `snippet`.
- Bounded retry wrapper honoring `Retry-After` on HTTP `429` and skipping cleanly on `401`/`403`.

### 4. Operational reporting

Emit per-source stats (`status`: `success | failed | skipped_unconfigured`, `queries_run`, `fetched`, `accepted_candidates`, `error_summary` with keys/tokens redacted) for downstream `GITHUB_STEP_SUMMARY` tables.

## Acceptance criteria

- Fixture-based unit tests (`tests/test_job_boards_collector.py`) cover Adzuna JSON, Jooble JSON, SerpApi Google Jobs JSON, RSS/Atom feeds, HTTP `429` backoff, `401`/missing-key skipping, redaction of Jooble API key in logs, redirects, malformed payloads, and 5 MB response caps.
- Running the collector locally with no API keys exits cleanly (`0` when unconfigured sources are marked skipped, never crashing with tracebacks).
- All emitted records validate against `jobs/schemas/job-item.schema.json` with `source_channel: "job_board"`.
- Zero secrets or raw query URLs containing keys appear in stdout, stderr, logs, or state files.

## Handoff

Proceed to [Step 3: Direct Vienna Clubs, Studios & Small Adverts Collectors](./03-clubs-studios-and-small-adverts-collectors.md) to cover employers and classifieds that never post on mainstream job aggregators.
