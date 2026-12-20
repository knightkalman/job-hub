# Step 3: Channels 2 & 3 — Direct Vienna Clubs, Studios & Small Adverts Collectors

## Goal

Capture high-value Vienna fitness openings that never reach mainstream job boards — directly from **clubs, boutique studios, 5-star hotel wellness centers, university/umbrella sports unions** (`club_direct`) and from **small adverts, classifieds, campus boards, and direct studio submissions** (`small_advert`, `community_submission`).

## Prerequisite

Complete [Step 1](./01-architecture-data-contracts-and-source-policy.md) and the shared HTTP/canonicalization utilities in `jobs/common.py` from [Step 2](./02-job-boards-and-aggregator-collectors.md).

## Agent instructions

Build `jobs/collectors/clubs.py`, `jobs/collectors/adverts.py`, `jobs/sources_clubs.json`, `jobs/sources_adverts.json`, and `jobs/submissions/` validation tooling. Prioritize structured ATS feeds and Schema.org `JobPosting` JSON-LD before lightweight HTML parsing. Strictly enforce `robots.txt`, never bypass CAPTCHAs/anti-bot checks or login walls, and strip all personal contact information from small adverts.

## Scope

### 1. Channel 2 (`club_direct`): Curated Vienna fitness employer registry (`jobs/sources_clubs.json`)

Organize sources into four tiers, checking each site's ATS provider and `robots.txt`:

1. **Major & Premium Vienna Health Clubs**
   - **Holmes Place Vienna** (Börseplatz, Hütteldorf, Millennium City) — strong international clientele; high PT & rent-a-spot demand
   - **John Harris Fitness** (Schottenring, Schillerplatz, DC Tower, Oper, etc.) — high-end executive clubs (verify `onlyfy`/Prescreen ATS endpoint)
   - **Manhattan Fitness Vienna** (`manhattan.at/wien/jobs/`)
   - **Fitinn** (`karriere.fitinn.at`)
   - **EVO Fitness** (`evofitness.de/karriere` — filter to Vienna clubs)
   - **Clever Fit** (`clever-fit.com/de/karriere/` — filter to Vienna studios)
   - **John Reed / McFIT (RSG Group)** — filter Vienna-Oper and Vienna clubs
2. **Boutique Pilates, Yoga, Cycling, Climbing & CrossFit Studios**
   - **Aware Pilates** (1060, 1190 — explicitly runs English & German Reformer classes)
   - **RYSE Movement** (1010 — hot Pilates, Reformer, yoga, studio host & trainer roles)
   - **YOU. Pilates** (1030), **Reformer Infinity / Power of Pilates**
   - **Doktor Yoga**, **Mandala Yoga**, and independent Vienna yoga collectives
   - **Vienna CrossFit & Hyrox boxes** (e.g., CrossFit Vienna, functional conditioning gyms)
   - **Climbing & bouldering gyms** (e.g., Boulderbar, Kletterhalle Wien)
3. **International Hotel Spas & Corporate Wellness in Vienna**
   - 5-star hotels (1010–1030) and corporate wellness providers operating public ATS feeds (e.g., Workday, SmartRecruiters, Onlyfy, Personio) — filter strictly to fitness/spa/wellness trainer roles.
4. **University & Austrian Umbrella Sports Associations**
   - **USI Wien** (`usi.at` — external course leaders, Pilates/yoga/fitness instructors)
   - **ZSU Schmelz / Jobs@Universität Wien** (`univie.ac.at` — sport science & coaching positions)
   - **SPORTUNION Wien** (`sportunion.at/wien/` & district clubs — group fitness, movement coaching, PRAE honorarium roles)
   - **ASKÖ WAT Wien** & regional Vienna sports clubs

### 2. Channel 2 Adapter Hierarchy (`jobs/collectors/clubs.py`)

Use the most resilient compliant adapter per club:

1. **Public ATS XML/JSON Feeds** (`personio_xml`, `greenhouse_api`, `lever_api`, `workable_api`, `recruitee_api`, `join_api`, `onlyfy_feed`): parse structured title, department, location, employment type, language, and canonical apply URL.
2. **Schema.org `JobPosting` JSON-LD Parser** (`jsonld`): fetch the allowlisted career page (checking `robots.txt` first), extract `<script type="application/ld+json">` nodes with `@type: "JobPosting"` (handling `@graph` wrappers), and map `title`, `hiringOrganization`, `jobLocation`, `employmentType`, `baseSalary`, `datePosted`, `validThrough`, and `description` (truncated/sanitized snippet).
3. **Minimal Allowlisted Career-Page Extractor** (`html_links`): only for static server-rendered career pages whose `robots.txt` allows access. Use per-source CSS/XPath/regex rules defined in `jobs/sources_clubs.json`, cap extracted items per page, and isolate layout-change errors so one redesigned studio site never fails the entire run.
4. **Manual / Speculative-Only Club Flag**: if a club has no open feed or blocks automated fetches, keep it in `public/clubs/clubs.json` with a direct career link and speculative-application note, and set `enabled: false` in `jobs/sources_clubs.json`.

### 3. Channel 3 (`small_advert` & `community_submission`): Classifieds, Campus Boards & Direct Submissions (`jobs/collectors/adverts.py`)

Cover small and informal adverts responsibly:

- **Austrian Classifieds & Small Adverts**:
  - `willhaben.at/jobs` (category: Sport- & Fitnesstraining) — check `robots.txt`/ToS first; **if blocked by anti-bot, CAPTCHA, or restrictive terms, do NOT bypass or scrape aggressively**. Route discovery through Step 4 search-engine sweeps or manual submissions instead.
  - **ÖH `Schwarzes Brett`** & **STUV Sport Schmelz** campus job boards — inspect public access and `robots.txt` before enabling.
  - **Public Community Feeds**: e.g., `r/wien` and `r/Austria` public RSS/JSON feeds filtered tightly to trainer hiring, cover-class subbing, or PT space-rental adverts (skipping seeker "looking for a job" posts!).
  - **Craigslist Vienna / local bulletin feeds**: only if publicly accessible over HTTPS RSS and compliant with terms.
- **Distinguish employer ads from job-seeker posts**:
  - Filter out `"I am a trainer looking for clients"` or `"Personal trainer offering services"` ads using hiring-intent vs. service-offer classifier patterns (`hiring`, `we are looking for`, `seeking a coach`, `sub needed`, `cover needed`, `rent a spot available` vs. `book a session`, `my rates`, `DM for coaching`, `I offer`).
- **GDPR / DSGVO PII Stripping**:
  - Strip emails, Austrian/international phone numbers (`+43`, `0660`, `0664`, `0676`, `0699`, etc.), WhatsApp/Telegram handles, and private street/door numbers from `snippet` before storing or publishing. Always link back to the original listing URL.
- **Community & Direct Studio Submissions (`jobs/submissions/`)**:
  - Provide `jobs/submissions/template.json` matching `job-item.schema.json` plus a GitHub Issue Form (`.github/ISSUE_TEMPLATE/submit-job.yml`) so Vienna studios, boutique owners, and expat community admins can submit English-only fitness jobs or subbing adverts directly via PR or issue.
  - Add a validator script (`jobs/validate_submissions.py`) rejecting non-HTTPS URLs, duplicate `item_id`s, German-mandatory ads, and personal contact data.

## Acceptance criteria

- `tests/test_clubs_collector.py` validates Personio XML, Greenhouse JSON, Lever JSON, JSON-LD `JobPosting` (single & `@graph`), `robots.txt` disallow handling, and isolated breakage when one club page changes markup.
- `tests/test_adverts_collector.py` validates hiring-intent vs. seeker/promo classification, GDPR PII stripping of emails and Austrian phone numbers, and graceful skipping of `enabled: false` / anti-bot-gated boards.
- `tests/test_submissions.py` validates `jobs/submissions/template.json` and rejects malformed, non-Vienna, or German-only submissions.
- At least 20 real Vienna clubs/studios/sports unions/boards are registered in `jobs/sources_clubs.json` with verified HTTPS URLs and documented `robots_checked_date` / `terms_notes`.

## Handoff

Proceed to [Step 4: Search Engine Discovery, Language/Location Filtering & Deduplication](./04-search-engine-discovery-and-language-location-filtering.md) to catch unlisted web postings and enforce strict English, Vienna, and fitness gates across all four channels.
