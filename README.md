# Job Hub Vienna

[![Deploy Job Hub website](https://github.com/knightkalman/job-hub/actions/workflows/pages.yml/badge.svg)](https://github.com/knightkalman/job-hub/actions/workflows/pages.yml)

An open, source-led aggregator for **English-only fitness, personal trainer, Pilates, yoga, CrossFit, and movement job postings in Vienna, Austria** — uniting job boards, direct Vienna club and studio career pages, small adverts and sports unions, and general web search results.

Hosted on GitHub Pages at: [https://knightkalman.github.io/job-hub/](https://knightkalman.github.io/job-hub/)

## Overview

Job Hub Vienna brings together a clean **white & rose-gold** static site with a phased implementation blueprint under [`/plan/`](./plan/):

- **Homepage (`/`)**: Introduces the Vienna English-only fitness job radar, live KPI counters, focus-area modals, and previews of the latest verified roles and tracked clubs.
- **Live Jobs (`/jobs/`)**: Searchable, filterable board by role category, source channel (`Job Board`, `Club Direct`, `Small Advert`, `Web Search`), and keyword. Starts in an honest pre-launch state (`items: []`) until the scheduled collectors in [`/plan/`](./plan/) are implemented.
- **Clubs & Sources (`/clubs/`)**: Curated directory of real Vienna fitness clubs, boutique studios, Austrian job portals, classifieds, and university/sports-union boards with direct HTTPS links.
- **Our Mission (`/mission/`)**: Explains the platform's strict English-in-Vienna focus, multi-channel discovery philosophy, and direct-attribution commitment.

## Implementation Plan

The complete step-by-step engineering plan lives under [`/plan/`](./plan/):

1. [Master Plan & Roadmap Index](./plan/README.md)
2. [Step 1 — Architecture, Data Contracts & Source Policy](./plan/01-architecture-data-contracts-and-source-policy.md)
3. [Step 2 — Job Boards & Aggregator API Collectors](./plan/02-job-boards-and-aggregator-collectors.md)
4. [Step 3 — Direct Vienna Clubs, Studios & Small Adverts Collectors](./plan/03-clubs-studios-and-small-adverts-collectors.md)
5. [Step 4 — Search Engine Discovery, Language/Location Filtering & Deduplication](./plan/04-search-engine-discovery-and-language-location-filtering.md)
6. [Step 5 — Optional Antigravity Enrichment & Verification](./plan/05-antigravity-enrichment-and-verification.md)
7. [Step 6 — White & Rose-Gold UI Integration & Accessibility](./plan/06-white-rose-gold-ui-and-site-integration.md)
8. [Step 7 — GitHub Actions Automation, Operations & Launch](./plan/07-automation-operations-and-launch.md)

## Architecture

- **Website**: Pure static site served from `public/` via GitHub Pages (`.github/workflows/pages.yml`).
- **Planned Pipeline**: Multi-channel Python collectors feeding strict English-only, Vienna-only, and fitness-domain verification gates, cross-source deduplication, optional Antigravity structured enrichment, and atomic updates to `public/jobs/jobs.json`.

## Local Preview

```bash
python3 -m http.server --directory public 8000
```

Open `http://localhost:8000/` in your browser.

## Disclaimers

Job Hub Vienna is a discovery index only. Every listing and club entry links directly to its original employer, job board, classified advert, or official organization. No personal contact details (emails, phone numbers, or private addresses) from small adverts are stored or republished.
