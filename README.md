# Job Hub Vienna

[![Deploy Job Hub website](https://github.com/knightkalman/job-hub/actions/workflows/pages.yml/badge.svg)](https://github.com/knightkalman/job-hub/actions/workflows/pages.yml)
[![Collect Vienna English fitness jobs (core)](https://github.com/knightkalman/job-hub/actions/workflows/job-hub-collect.yml/badge.svg)](https://github.com/knightkalman/job-hub/actions/workflows/job-hub-collect.yml)
[![Search-engine discovery sweep](https://github.com/knightkalman/job-hub/actions/workflows/job-hub-search-sweep.yml/badge.svg)](https://github.com/knightkalman/job-hub/actions/workflows/job-hub-search-sweep.yml)

An open, source-led aggregator for **English-only fitness, personal trainer, Pilates, yoga, CrossFit, and movement job postings in Vienna, Austria** — uniting job boards, direct Vienna club and studio career pages, small adverts and sports unions, and general web search results.

Hosted on GitHub Pages at: [https://knightkalman.github.io/job-hub/](https://knightkalman.github.io/job-hub/)

## What's Included

- **Website (`public/`)**: Pure static **white & rose-gold** site with:
  - Homepage (`/`) with live counters, interactive focus-area modals, and latest job/club previews.
  - Live Jobs (`/jobs/`) with Role, Channel, Employment Type (`Full/Part-time`, `Freelance`, `Rent-a-Spot`, `Subbing`), Vienna District (`1010–1230`), Sort, URL deep-linking, and stale/partial-run banners.
  - Clubs & Sources (`/clubs/`) directory of **24 verified Vienna clubs, boutique studios, climbing gyms, job boards, classifieds, and sports unions** with live open-role cross-reference badges.
  - Our Mission (`/mission/`).
- **Automated Pipeline (`jobs/`)**:
  - Versioned Draft 2020-12 schemas (`jobs/schemas/`, `clubs/schemas/`) and policy (`jobs/policy.md`).
  - Channel 1 (`jobs/collectors/job_boards.py`): Adzuna AT, Jooble AT, SerpApi Google Jobs, Arbeitnow public API, RSS/Atom, JSON-LD/HTML boards.
  - Channel 2 (`jobs/collectors/clubs.py`): Personio XML, Greenhouse, Lever, Workable, Recruitee, Join/Onlyfy, WordPress REST JSON, JSON-LD, and `robots.txt`-checked career pages.
  - Channel 3 (`jobs/collectors/adverts.py`): Hiring-intent vs. seeker/promo filtering, GDPR PII stripping, community PR submissions (`jobs/submissions/template.json`), and GitHub Issue Form (`.github/ISSUE_TEMPLATE/submit-job.yml`).
  - Channel 4 (`jobs/collectors/search_discovery.py`): Budgeted Brave, Google CSE, Tavily, and SerpApi web sweeps with URL verification.
  - Three hard verification gates (`jobs/filters/language.py`, `location.py`, `domain.py`) blocking German-only, English-title/German-body, mandatory-German clauses, `Vienna, VA`/other cities, and non-fitness `"trainer"` false positives.
  - Cross-source deduplication & 30-day expiry (`jobs/dedupe.py`).
  - Optional sandboxed Antigravity verification & neutral summaries (`jobs/enricher.py`).
  - Atomic feed publisher (`jobs/publish_metadata.py`) and unified CLI (`jobs/pipeline.py`).
- **Automation & Docs**:
  - GitHub Actions workflows under `.github/workflows/`.
  - Operations & secrets runbook: [`docs/operations.md`](./docs/operations.md).
  - Original engineering plan: [`plan/`](./plan/README.md).

## Local Development & Verification

```bash
pip install -r requirements-ci.txt
python3 -m jobs.validate_submissions
python3 -m unittest discover -s tests -v
python3 -m jobs.pipeline --mode core --state .job-hub-state/candidates.json --output public/jobs/jobs.json --run-id local --publish
python3 -m http.server --directory public 8000
```

Open `http://localhost:8000/` in your browser.

## Disclaimers

Job Hub Vienna is a discovery index only. Every listing and club entry links directly to its original employer, job board, classified advert, or official organization. No personal contact details (emails, phone numbers, chat handles, or private apartment identifiers) from small adverts are stored or republished.
