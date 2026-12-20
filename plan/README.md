# Job Hub Vienna — Implementation Plan

## Project summary

Build an automated, daily-updated job discovery platform for **English-language fitness, personal trainer, group instructor, Pilates, yoga, CrossFit, and movement roles in Vienna, Austria** — pulling from every compliant source channel available:

1. **Job websites & aggregator APIs** (Adzuna Austria, Jooble Austria, SerpApi Google Jobs covering `karriere.at`, `stepstone.at`, `indeed.at`, `hokify.at`, `metajob.at`, `ams.at`, plus English-friendly portals such as `englishjobs.at` and `jobsinvienna.com`).
2. **Direct Vienna club, studio, hotel wellness & sports-union postings** (premium chains, boutique Pilates/yoga/CrossFit studios, 5-star hotel spas, USI Wien, ZSU Schmelz / Uni Wien, SPORTUNION Wien, and ASKÖ WAT Wien).
3. **Small adverts, Austrian classifieds & community boards** (`willhaben.at/jobs`, ÖH `Schwarzes Brett`, public community boards, and PR/Issue-based direct studio submissions for freelance, subbing, and rent-a-spot adverts).
4. **General search engine discovery sweeps** (budgeted search API queries uncovering unlisted studio pages, public ATS feeds, and niche English trainer calls across the open web).

The seven implementation steps below are sequential and designed to be handed to coding agents one at a time. Each step defines its goal, prerequisite, agent instructions, scope, acceptance criteria, and handoff.

## Current implementation status

- **Scaffolded now:**
  - Repository foundation (`.gitignore`, `requirements.txt`, `requirements-ci.txt`, `README.md`).
  - Static white & rose-gold website shell under `public/` (`/`, `/jobs/`, `/clubs/`, `/mission/`, vector artwork, responsive CSS, hide-on-scroll header, interactive area modals, and client-side filtering).
  - Curated Vienna club, studio, job-board, classifieds, and sports-union directory in `public/clubs/clubs.json`.
  - GitHub Pages deployment workflow in `.github/workflows/pages.yml`.
  - Empty, honest pre-launch feed in `public/jobs/jobs.json` (`publication_status: "pending_collector_setup"`, `items: []`).
- **Not yet implemented (Steps 01–07 below):**
  - Versioned JSON schemas and source registries (`jobs/schemas/`, `jobs/sources_*.json`).
  - Multi-channel collectors (job boards, direct clubs/ATS, small adverts, search engine discovery).
  - Strict English-only, Vienna-only, and fitness-domain filtering gates plus cross-source deduplication and stale-listing expiry.
  - Optional unattended Antigravity enrichment and verification layer.
  - Live data publishing pipeline (`jobs/publish_metadata.py`) and scheduled GitHub Actions workflows.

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
