# Job Hub Vienna — Implementation Plan

## Project summary

Build an automated, daily-updated job discovery platform for **English-language fitness, personal trainer, group instructor, Pilates, yoga, CrossFit, and movement roles in Vienna, Austria** — pulling from every compliant source channel available:

1. **Job websites & aggregator APIs** (Adzuna Austria, Jooble Austria, SerpApi Google Jobs covering `karriere.at`, `stepstone.at`, `indeed.at`, `hokify.at`, `metajob.at`, `ams.at`, plus English-friendly portals such as `englishjobs.at` and `jobsinvienna.com`).
2. **Direct Vienna club, studio, hotel wellness & sports-union postings** (premium chains, boutique Pilates/yoga/CrossFit studios, 5-star hotel spas, USI Wien, ZSU Schmelz / Uni Wien, SPORTUNION Wien, and ASKÖ WAT Wien).
3. **Small adverts, Austrian classifieds & community boards** (`willhaben.at/jobs`, ÖH `Schwarzes Brett`, public community boards, and PR/Issue-based direct studio submissions for freelance, subbing, and rent-a-spot adverts).
4. **General search engine discovery sweeps** (budgeted search API queries uncovering unlisted studio pages, public ATS feeds, and niche English trainer calls across the open web).

The seven implementation steps below are sequential and designed to be handed to coding agents one at a time. Each step defines its goal, prerequisite, agent instructions, scope, acceptance criteria, and handoff.

## Current implementation status

- **Implemented (Steps 1–7):**
  - Repository foundation, versioned Draft 2020-12 JSON schemas (`jobs/schemas/`, `clubs/schemas/`), policy (`jobs/policy.md`), takedown blocklist, and `jobs/schema_utils.py`.
  - Shared HTTP/robots/canonicalization/PII utilities (`jobs/common.py`).
  - All 4 source-channel collectors: `jobs/collectors/job_boards.py`, `clubs.py`, `adverts.py`, and `search_discovery.py` with curated registries (`jobs/sources_*.json`), community submission template (`jobs/submissions/template.json`), GitHub Issue Form (`.github/ISSUE_TEMPLATE/submit-job.yml`), and `jobs/validate_submissions.py`.
  - Strict verification gates (`jobs/filters/language.py`, `location.py`, `domain.py`) and cross-source deduplication & 30-day expiry (`jobs/dedupe.py`).
  - Optional sandboxed Antigravity enrichment & deterministic safety override layer (`jobs/enricher.py`, pending maintainer API secret for live LLM calls).
  - Atomic public feed publisher (`jobs/publish_metadata.py`) and unified CLI orchestrator (`jobs/pipeline.py`).
  - Full white & rose-gold website (`public/`) with Role, Channel, Employment Type, Vienna District (`1010–1230`), Sort, URL deep-linking, stale/partial-run banners, and live open-role club badges across 22 verified sources.
  - Scheduled GitHub Actions workflows (`.github/workflows/job-hub-collect.yml`, `job-hub-search-sweep.yml`, `validate-submissions.yml`, `pages.yml`), operations runbook (`docs/operations.md`), and comprehensive unit tests (`tests/`).
- **Pending external credentials (optional):**
  - Add `ADZUNA_APP_ID`/`ADZUNA_APP_KEY`, `JOOBLE_API_KEY`, `SERPAPI_API_KEY`, `BRAVE_SEARCH_API_KEY`, and optionally `ANTIGRAVITY_API_KEY` as repository secrets to activate Phases B–D (see [`../docs/operations.md`](../docs/operations.md)).

## End-to-end architecture

```mermaid
flowchart LR
  subgraph Sources["4 Source Channels"]
    B["Job Websites & APIs"]
    C["Clubs, Studios & ATS"]
    A["Small Adverts & Submissions"]
    S["Search Engine Sweeps"]
  end

  subgraph Gates["Verification & Hygiene"]
    L["English-Only & No-Mandatory-German Gate"]
    V["Vienna, Austria Location Gate"]
    D["Fitness Domain & False-Positive Gate"]
    X["Dedupe & Expiry Engine"]
  end

  E["Optional Antigravity Enrichment (gated)"]
  P["Atomic Publisher (jobs/publish_metadata.py)"]
  G["GitHub Pages (public/jobs/jobs.json & public/clubs/clubs.json)"]

  B --> L
  C --> L
  A --> L
  S --> L
  L --> V --> D --> X
  X --> E --> P --> G
  X --> P
```

## Plan files

| Step | Document | Focus |
| --- | --- | --- |
| 1 | [Architecture, Data Contracts & Source Policy](./01-architecture-data-contracts-and-source-policy.md) | Canonical schemas, taxonomy, Austrian employment types, GDPR & compliance rules, Antigravity decision gate |
| 2 | [Job Boards & Aggregator API Collectors](./02-job-boards-and-aggregator-collectors.md) | Channel 1: Adzuna AT, Jooble AT, SerpApi Google Jobs, expat/open job boards |
| 3 | [Direct Vienna Clubs, Studios & Small Adverts Collectors](./03-clubs-studios-and-small-adverts-collectors.md) | Channels 2 & 3: ATS feeds, JSON-LD career pages, classifieds, sports unions, community submissions |
| 4 | [Search Engine Discovery, Language/Location Filtering & Deduplication](./04-search-engine-discovery-and-language-location-filtering.md) | Channel 4: Budgeted web search + 3 hard verification gates + cross-source deduplication & expiry |
| 5 | [Optional Antigravity Enrichment & Verification](./05-antigravity-enrichment-and-verification.md) | Sandboxed LLM verification for hidden German clauses, scam checks, certifications & neutral summaries |
| 6 | [White & Rose-Gold UI Integration & Accessibility](./06-white-rose-gold-ui-and-site-integration.md) | Design tokens, district/employment filters, deep links, live club counts, WCAG AA & mobile checks |
| 7 | [GitHub Actions Automation, Operations & Launch](./07-automation-operations-and-launch.md) | Scheduled workflows, secrets matrix, monitoring, takedown runbooks & phased rollout checklist |

## Hard product rules (non-negotiable)

1. **Vienna, Austria only:** Exclude `Vienna, VA`, `Vienna, Virginia`, `Vienna, WV/OH/GA/IL/ME`, and non-Vienna Austrian cities unless Vienna (`Wien`, postal codes `1010`–`1230`) is explicitly an active job location.
2. **English-language only:** Reject German-only postings **and** English-titled postings that require fluent/mandatory German in the description.
3. **Fitness & movement domain only:** Reject false positives commonly returned by `"English trainer Vienna"` queries (language/ESL teachers, Business English tutors, IT/SAP/sales trainers, AI/RLHF trainers, dog trainers, driving instructors).
4. **Compliance & privacy:** Respect `robots.txt` and site terms of service. Never bypass CAPTCHAs, anti-bot walls, or login screens. Strip personal phone numbers, personal email addresses, and home addresses from small adverts (GDPR/DSGVO minimization) and link directly to original sources.
5. **No fabricated listings & no secret leakage:** Never populate `public/jobs/jobs.json` with synthetic jobs. Never commit API keys, private content bundles, or raw audit logs.

## Required architecture gate

Before enabling Step 5 (`google-antigravity` unattended enrichment) inside GitHub Actions, verify the official API/SDK path, credentials, billing/quotas, and data-processing terms in the target runtime. Steps 1–4 and 6–7 must operate cleanly in **deterministic metadata-only mode** with zero LLM dependency if that gate is not yet configured.

## Completion

The platform is ready for full production launch when all four source channels run on schedule (or gracefully skip unconfigured optional API keys), every published job passes the English, Vienna, and fitness gates with a working canonical link, duplicates across channels merge cleanly, stale/filled roles expire automatically, the white & rose-gold UI renders accurately on desktop and mobile (including iOS Safari), and monitoring plus GDPR takedown procedures are verified.
