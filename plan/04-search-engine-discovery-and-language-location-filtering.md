# Step 4: Channel 4 — Search Engine Discovery, Language/Location Filtering & Deduplication

## Goal

Discover unlisted Vienna English-only fitness jobs across the open web via budgeted search-engine APIs (`search_engine`), pass **every** candidate from all four channels through three strict verification gates (**English-only**, **Vienna-only**, **Fitness-domain-only**), and merge cross-source duplicates while expiring stale postings.

## Prerequisite

Complete [Step 1](./01-architecture-data-contracts-and-source-policy.md), [Step 2](./02-job-boards-and-aggregator-collectors.md), and [Step 3](./03-clubs-studios-and-small-adverts-collectors.md).

## Agent instructions

Build `jobs/collectors/search_discovery.py`, `jobs/filters/language.py`, `jobs/filters/location.py`, `jobs/filters/domain.py`, and `jobs/dedupe.py`. Design the three filters as pure, deterministic, thoroughly unit-tested Python modules with zero external API requirement so they protect every channel identically.

## Scope

### 1. Channel 4 (`search_engine`): Budgeted web discovery (`jobs/collectors/search_discovery.py`)

Implement pluggable search-API adapters controlled by environment secrets (never scraping Google HTML directly or bypassing anti-bot challenges):

- **Brave Search API** (`BRAVE_SEARCH_API_KEY`): `https://api.search.brave.com/res/v1/web/search` (`country=AT`, `search_lang=en`, `freshness=pm`)
- **Google Programmable Search JSON API** (`GOOGLE_CSE_API_KEY`, `GOOGLE_CSE_ID`)
- **Tavily Search API** (`TAVILY_API_KEY`) or **SerpApi Web Search** (`SERPAPI_API_KEY`)

Use rotating query packs stored in `jobs/sources_search.json`:
1. **Unlisted Vienna boutique studios & gyms**:
   - `("personal trainer" OR "fitness coach") "Vienna" ("hiring" OR "apply" OR "join our team") -site:linkedin.com`
   - `("reformer pilates" OR "pilates instructor" OR "yoga teacher") "Vienna" ("hiring" OR "we are looking" OR "sub" OR "cover")`
   - `("crossfit coach" OR "hyrox" OR "strength coach" OR "cycling instructor") "Vienna" ("apply" OR "careers")`
2. **Public ATS domain sweeps**:
   - `(site:jobs.personio.de OR site:jobs.personio.at OR site:join.com OR site:apply.workable.com OR site:boards.greenhouse.io OR site:jobs.lever.co) "Vienna" ("fitness" OR "trainer" OR "pilates" OR "yoga" OR "coach")`
3. **Freelance, subbing & rent-a-spot small adverts**:
   - `("rent a spot" OR "freelance trainer" OR "studio space" OR "subbing") ("personal trainer" OR "pilates" OR "yoga") "Vienna"`
4. **Expat & local Austrian board index hits**:
   - `(site:willhaben.at/jobs OR site:karriere.at OR site:hokify.at OR site:englishjobs.at OR site:jobsinvienna.com) ("personal trainer" OR "fitness" OR "pilates" OR "yoga" OR "coach") "Vienna"`

**Secondary metadata verifier** for each search result URL:
- Reject spam, scraper clones, paywalled PDFs, non-HTTPS URLs, and low-trust aggregator domains (`blocklist_domains` in `jobs/sources_search.json`).
- Check `robots.txt` before fetching page metadata.
- Record HTTP status (`200` kept; `404`/`410` discarded or marked `expired`), extract `<title>`, meta description, and Schema.org `JobPosting` JSON-LD if present.
- Enforce strict `max_queries_per_run` and per-domain concurrency caps so API budgets never spike.

### 2. Three mandatory verification gates (`jobs/filters/`)

Every candidate from **all channels** (`job_board`, `club_direct`, `small_advert`, `search_engine`, `community_submission`) must pass all three gates before entering `public/jobs/jobs.json`:

#### Gate A: Strict English-Only (`jobs/filters/language.py`)
1. **German-only rejection**: compute English vs. German function-word/stopword ratio (`the, and, with, you, our, for, role, apply, join, team, experience` vs. `und, mit, für, wir, dich, deine, suchen, aufgaben, bewerbung, vollzeit, teilzeit, kenntnisse, m/w/d, stunden, gehalt`). Reject postings whose text is predominantly German or carries German-only boilerplate (`"Wir suchen"`, `"Deine Aufgaben"`, `"Was wir bieten"`, `"Bewerbung an"`, `"m/w/d"` when body is German).
2. **Mandatory-German clause blocker (critical for Vienna!)**: many Vienna clubs publish English-titled ads (`"Personal Trainer (m/w/d) — Vienna"`) that hide mandatory German inside the body. Explicitly scan for and **reject** phrases like:
   - `"fluent German"`, `"German required"`, `"German mandatory"`, `"native German"`, `"C1 German"`, `"C2 German"`, `"B2 German required"`
   - `"sehr gute Deutschkenntnisse"`, `"Deutsch auf Muttersprachenniveau"`, `"Deutschkenntnisse erforderlich"`, `"fließend Deutsch"`, `"Deutsch C1"`, `"Deutsch B2"`
3. **Eligible tagging**: tag verified postings with `english_primary` and either `no_german_required` (explicitly states English-only / no German needed) or `german_optional` (e.g., `"German is a plus / bonus"`, `"German is nice to have"`). Ambiguous short headlines with no German-clause confirmation get `german_requirement: "unknown"` and `verification_signals.german_clause_check: "unclear"` so Step 5 or human reviewers can inspect them.

#### Gate B: Strict Vienna, Austria Location (`jobs/filters/location.py`)
- Positive match required on `Vienna`, `Wien`, postal codes `1010`–`1230` (`\b1(0[1-9]|1[0-9]|2[0-3])0\b`), or named Vienna districts (`Innere Stadt`, `Leopoldstadt`, `Landstraße`, `Wieden`, `Margareten`, `Mariahilf`, `Neubau`, `Josefstadt`, `Alsergrund`, `Favoriten`, `Simmering`, `Meidling`, `Hietzing`, `Penzing`, `Rudolfsheim-Fünfhaus`, `Ottakring`, `Hernals`, `Währing`, `Döbling`, `Brigittenau`, `Floridsdorf`, `Donaustadt`, `Liesing`).
- Extract `vienna_district` (`"1010"`–`"1230"` or `null`).
- **Disambiguation rejects**:
  - US cities: `"Vienna, VA"`, `"Vienna, Virginia"`, `"Vienna, WV"`, `"Vienna, OH"`, `"Vienna, GA"`, `"Vienna, IL"`, `"Vienna, ME"`, `"22180"`, `"22181"`, `"22182"`, `"Fairfax County"`.
  - Other Austrian cities (`Graz`, `Salzburg`, `Innsbruck`, `Linz`, `Klagenfurt`, `Bregenz`) unless Vienna/Wien is explicitly listed as a work location too.
  - Purely `"remote global"` jobs not actually tied to Vienna.

#### Gate C: Fitness & Movement Domain (`jobs/filters/domain.py`)
- Require at least one positive fitness/movement/wellness term (`personal trainer`, `fitness coach`, `fitness instructor`, `pilates`, `reformer`, `yoga`, `crossfit`, `hyrox`, `hiit`, `bootcamp`, `cycling instructor`, `spinning`, `barre`, `strength and conditioning`, `kettlebell`, `calisthenics`, `gym trainer`, `studio host` with fitness context, `swimming coach`, `boxing coach`, `mobility coach`, `wellness coach`).
- **Hard-block non-fitness `"trainer"` false positives**:
  - Language: `"english trainer"`, `"language trainer"`, `"business english"`, `"esl"`, `"tefl"`, `"tesol"`, `"german teacher"`, `"deutschtrainer"`, `"sprachschule"`
  - Corporate / Tech: `"it trainer"`, `"sap trainer"`, `"software trainer"`, `"sales trainer"`, `"leadership trainer"`, `"communication trainer"`, `"corporate trainer"`, `"agile coach"`, `"scrum"`, `"devops"`
  - AI / Misc: `"ai trainer"`, `"llm trainer"`, `"rlhf"`, `"data annotat"`, `"dog trainer"`, `"hundetrainer"`, `"horse trainer"`, `"driving instructor"`, `"fahrschule"`
- Assign primary `role_category` and controlled tags (`reformer_pilates`, `personal_training`, `group_fitness`, `crossfit`, `hyrox`, `yoga`, `barre`, `cycling`, `swimming`, `strength_conditioning`, `rent_a_spot`, `freelance`, `subbing`, `english_verified`, `sports_union_prae`).

### 3. Cross-source deduplication & expiry (`jobs/dedupe.py`)

- Primary key: `item_id = sha256(canonical_source_url)`.
- Cross-source merge key: `dedupe_fingerprint = sha256(f"{norm_employer}|{norm_role_core}|{district_or_vienna}")` (ignoring suffixes like `(m/w/d)`, `(f/m/d)`, `Vienna`, `Austria`, `full-time`, `part-time`).
- **Canonical URL priority when merging duplicates**: `club_direct` > `community_submission` > `job_board` > `small_advert` > `search_engine`.
- Store secondary sightings in `alternate_urls` so the UI can show `"Also seen on: Karriere.at, Adzuna"`.
- **Expiry rules**:
  - Mark `expired` immediately if `expires_at < today` or secondary verifier sees HTTP `404`/`410` or `"job no longer available"` / `"position filled"`.
  - Expire unseen listings automatically after 30 days since `last_seen_at`.
  - Retain expired records in private state for 60 days so a stale URL isn't mistakenly re-added as brand new, then prune.

## Acceptance criteria

- `tests/test_language_filter.py` covers pure English ads, German-only ads, English-titled ads hiding `"sehr gute Deutschkenntnisse"` or `"fluent German required"`, English ads with `"German is a plus"`, and short ambiguous snippets.
- `tests/test_location_filter.py` covers `Vienna`, `Wien`, `1010`–`1230` district extraction, `Vienna, VA` rejection, `Graz only` rejection, and `Graz / Vienna` acceptance.
- `tests/test_domain_filter.py` rejects `Business English Trainer`, `SAP Trainer`, `AI Data Trainer`, `Dog Trainer`, and `Agile Coach`, while classifying all 6 fitness `role_category` values accurately.
- `tests/test_dedupe.py` merges identical jobs seen on `club_direct` + `job_board` + `search_engine`, keeps `club_direct` canonical, preserves `alternate_urls`, and expires jobs after 30 unseen days.
- `tests/test_search_discovery.py` verifies query budget enforcement, `blocklist_domains`, `robots.txt` compliance, and HTTP `404`/`410` expiry detection.

## Handoff

Proceed to [Step 5: Optional Antigravity Enrichment & Verification](./05-antigravity-enrichment-and-verification.md) to handle ambiguous clauses, scam detection, and concise structured summaries.
