# Step 1: Architecture, Data Contracts & Source Policy

## Goal

Establish the canonical, versioned JSON schemas, role taxonomy, Austrian employment classifications, compliance/GDPR rules, and the unattended Antigravity decision gate required before building any collector.

## Prerequisite

Review the scaffolded repository structure ([`../README.md`](../README.md)), static website shell (`public/`), and Pages workflow ([`../.github/workflows/pages.yml`](../.github/workflows/pages.yml)). Keep the public website purely static and hosted via GitHub Pages unless a documented requirement justifies a server.

## Agent instructions

Implement only the foundational schemas, source-policy documentation, and registry validators needed by Steps 2–7. Do not build collectors or publish live job items yet. Ensure every schema uses JSON Schema Draft 2020-12 with `"additionalProperties": false` so unexpected fields or accidental personal data cannot slip into public artifacts.

## Scope

### 1. Versioned JSON schemas

Create the following schemas under `jobs/schemas/` and `clubs/schemas/`:

- **`jobs/schemas/job-item.schema.json`** — Canonical normalized job candidate record:
  - `schema_version`: const `1`
  - `item_id`: SHA-256 hex digest (`^[a-f0-9]{64}$`) of the canonical HTTPS `source_url`
  - `dedupe_fingerprint`: normalized cross-source key (`sha256` or slug of `employer|role_core|district_or_city`)
  - `source_id`: snake_case registry identifier (`^[a-z0-9_]+$`)
  - `source_channel`: enum `["job_board", "club_direct", "small_advert", "search_engine", "community_submission"]`
  - `source_record_id`: upstream identifier string
  - `title`: non-empty string, max 300 chars
  - `employer`: non-empty string, max 200 chars (use `"Independent / Studio (via <source>)"` when a small advert omits company name)
  - `location_city`: const `"Vienna"` (non-Vienna jobs are rejected before state storage)
  - `vienna_district`: string matching `^1(0[1-9]|1[0-9]|2[0-3])0$` (`"1010"`–`"1230"`) or `null`
  - `work_mode`: enum `["on_site", "hybrid", "outdoor_vienna", "mobile_client_home", "unknown"]`
  - `employment_type`: enum `["full_time", "part_time", "freelance", "rent_a_spot", "subbing", "internship", "unknown"]`
  - `language_detected`: const `"en"` (or `["en", "bilingual_en_first"]` for verified English-led postings during candidate staging; public feed exposes only English-eligible roles)
  - `language_confidence`: number `0.0`–`1.0`
  - `german_requirement`: enum `["none", "optional", "unknown"]` (`"required"` is strictly rejected from publication)
  - `role_category`: enum `["personal_training", "group_studio", "pilates_yoga", "crossfit_functional", "club_wellness", "sports_coaching"]`
  - `tags`: unique array of normalized lowercase slugs (`^[a-z0-9][a-z0-9_-]{0,49}$`)
  - `compensation_raw`: string (max 160 chars) or `null` (preserve Austrian KV/salary transparency figures when stated)
  - `posted_date`: ISO date (`YYYY-MM-DD`) or `null`
  - `posted_date_precision`: enum `["day", "month", "year", "unknown"]`
  - `posted_date_raw`: string (max 80 chars) or `null`
  - `first_seen_at`, `last_seen_at`, `last_updated`: ISO 8601 UTC date-time
  - `expires_at`: ISO date (`YYYY-MM-DD`) or `null`
  - `source_url`: canonical HTTPS URL (tracking params stripped, no credentials)
  - `alternate_urls`: unique array of `{ "source_channel": ..., "source_id": ..., "url": "https://..." }` for merged duplicates
  - `content_access_basis`: enum `["public_api_metadata", "public_rss_feed", "public_ats_feed", "public_jsonld_metadata", "public_career_page_metadata", "public_search_api_metadata", "community_submission"]`
  - `snippet`: short excerpt (max 500 chars) or `null` — sanitized, stripped of HTML and personal contact details
  - `summary`: neutral 1–2 sentence enrichment summary (max 500 chars) or `null` (populated only by Step 5)
  - `verification_signals`: object recording `{ "english_gate": "pass", "vienna_gate": "pass", "domain_gate": "pass", "german_clause_check": "pass" | "unclear", "http_status": 200 | null }`
  - `review_state`: enum `["candidate", "verified", "needs_review", "rejected", "expired"]`
  - `run_id`: string (max 100 chars)

- **`jobs/schemas/source-registry.schema.json`** — Registry contract for all four source families (`source_id`, `name`, `publisher`, `channel`, `adapter_type`, `endpoint_url`, `allowed_domains`, `rate_limit_rpm`, `robots_checked_date`, `terms_url`, `terms_notes`, `requires_secret`, `enabled`, `last_checked_date`).
- **`jobs/schemas/public-feed.schema.json`** — Public artifact contract for `public/jobs/jobs.json` (`schema_version`, `publication_status`, `generated_at`, `last_successful_collection`, `collection_status`, `sources_succeeded`, `sources_total`, `source_results`, `channel_counts`, `items`).
- **`jobs/schemas/permitted-content.schema.json`** — Private authorization-gated input bundle schema for Step 5 enrichment (gitignored).
- **`jobs/schemas/enriched-job.schema.json`** — Private output schema for Step 5 Antigravity verification records (gitignored until approved/published).
- **`clubs/schemas/club-directory.schema.json`** — Schema matching `public/clubs/clubs.json` so directory entries stay validated.

### 2. Fitness role taxonomy & explicit non-fitness exclusions

Define strict category boundaries and representative titles:

- **`personal_training`**: Personal Trainer, 1:1 Strength Coach, Private Fitness Coach, Athletic Performance Coach, Online/Hybrid PT based in Vienna.
- **`group_studio`**: Group Fitness Instructor, HIIT / Bootcamp Coach, Indoor Cycling / Spinning Instructor, Dance Fitness / Zumba / Barre Instructor, Aqua Fitness Instructor.
- **`pilates_yoga`**: Reformer Pilates Instructor, Mat Pilates Teacher, Vinyasa / Hatha / Yin / Hot Yoga Teacher, Breathwork & Mobility Instructor.
- **`crossfit_functional`**: CrossFit Level 1/2/3 Coach, Functional Fitness Coach, Hyrox / Conditioning Coach, Olympic Weightlifting Coach, Kettlebell / Calisthenics Coach.
- **`club_wellness`**: Gym Floor Trainer, Club Host / Studio Host (fitness studios), Wellness / Spa Fitness Coordinator, Studio Manager (fitness), Member Experience Specialist (international gyms), Recovery / Mobility Specialist.
- **`sports_coaching`**: Strength & Conditioning Coach, Swimming / Running / Triathlon Coach, Climbing / Bouldering Coach, Boxing / Kickboxing / Martial Arts Fitness Coach, Youth / University Movement Coach (`USI` / `SPORTUNION`).

**Explicit non-fitness exclusions** (commonly pollute `"English trainer Vienna"` searches):
- Language teachers / ESL / TEFL / TESOL / Business English trainers / German tutors
- Corporate soft-skills, sales, leadership, communication, or presentation trainers
- IT, software, SAP, Agile, DevOps, cloud, cybersecurity, or technical trainers
- AI / LLM / RLHF data trainers or annotation specialists
- Dog, equine, or animal trainers; driving instructors; flight/aviation simulators

### 3. Austrian employment & compensation context

Document the Austrian contract patterns so collectors, filters, and the UI label them accurately:
- **Vollzeit / Teilzeit / Geringfügig** → `full_time` / `part_time` (preserve statutory Kollektivvertrag / KV minimum salary text in `compensation_raw`).
- **Freier Dienstnehmer / Selbstständig / Honorarbasis** → `freelance`.
- **Rent-a-Spot / Flächenmiete / Studio Sublet** → `rent_a_spot` (very common at Vienna clubs like Holmes Place and John Harris where independent PTs pay a monthly floor fee or revenue share).
- **Vertretung / Subbing / Cover Teacher** → `subbing` (very common in boutique Pilates/yoga/cycling studios).
- **Übungsleiterpauschale (PRAE)** → tag `sports_union_prae` under `freelance` or `subbing` for Austrian sports clubs.

### 4. Source compliance, copyright & GDPR (DSGVO) policy

- Fetch only public APIs, RSS/Atom feeds, public ATS endpoints, Schema.org `JobPosting` metadata, and `robots.txt`-permitted pages.
- Never circumvent logins, paywalls, CAPTCHAs, Cloudflare/anti-bot gates, or rate limits.
- **No full-description republishing**: store and publish only normalized metadata, short neutral snippets (max 500 chars), and direct links to the canonical posting URL.
- **GDPR / DSGVO minimization for small adverts**: regex-strip personal email addresses, phone numbers, WhatsApp links, and private apartment addresses before writing state or `public/jobs/jobs.json`. Candidates always contact the poster on the original source platform.
- Define a 30-day retention/expiry window for unseen postings and a documented takedown procedure (see Step 7).

### 5. Required Antigravity decision gate (for Step 5)

Record an evidence-backed go/no-go check before implementing Step 5:
- Verify official `google-antigravity` Python SDK unattended execution in GitHub Actions (not desktop-only).
- Confirm secret handling (`ANTIGRAVITY_API_KEY` / `GEMINI_API_KEY` / `GOOGLE_API_KEY`), billing limits, and data-processing terms for external job-posting snippets.
- **Fallback rule**: Steps 2, 3, 4, 6, and 7 must work completely without Antigravity credentials using deterministic Python verification rules.

## Acceptance criteria

- All 6 JSON schemas validate cleanly against Draft 2020-12 and include unit tests covering valid and invalid payloads (including rejecting `"german_requirement": "required"`, non-Vienna locations, and unexpected extra fields).
- `jobs/policy.md` documents the taxonomy, exclusion list, Austrian employment labels, robots/ToS policy, GDPR stripping regexes, and takedown rules.
- `public/clubs/clubs.json` passes `clubs/schemas/club-directory.schema.json`.
- Antigravity unattended-integration decision gate is recorded with an explicit status (`go`, `pending_secret`, or `deferred`).

## Handoff

Proceed to [Step 2: Job Boards & Aggregator API Collectors](./02-job-boards-and-aggregator-collectors.md) using the validated schemas and registry format defined here.
