# Step 6: White & Rose-Gold UI Integration & Accessibility

## Goal

Connect the validated `public/jobs/jobs.json` and `public/clubs/clubs.json` feeds to the white & rose-gold static website under `public/`, upgrading filters, district controls, employment badges, and mobile/accessibility ergonomics.

## Prerequisite

Complete [Step 4](./04-search-engine-discovery-and-language-location-filtering.md) (and optionally [Step 5](./05-antigravity-enrichment-and-verification.md)) so `jobs/publish_metadata.py` produces schema-valid `public/jobs/jobs.json`.

## Agent instructions

Build on the white & rose-gold design system already scaffolded in `public/styles.css`, `public/landing.css`, `public/jobs/`, `public/clubs/`, and `public/mission/`. Preserve pure static delivery (zero build step, zero runtime frameworks, zero trackers). Enforce WCAG AA contrast on every white/rose-gold text pairing.

## Scope

### 1. Canonical white & rose-gold design tokens (preserve across all updates)

| Token | Value | Purpose |
| --- | --- | --- |
| `--bg-canvas` | `#ffffff` | Pure crisp white page background |
| `--bg-surface` | `#fdf9f8` | Soft alabaster-blush surface washes & footer |
| `--bg-tint` | `#fbf1ee` | Subtle rose-champagne badge & pill backgrounds |
| `--rose-gold` | `#b76e79` | Primary metallic rose-gold accent, borders, buttons |
| `--rose-gold-deep` | `#8f4b57` | High-contrast burnished rose-gold text (>6:1 on white) |
| `--rose-gold-light` | `#d9a197` | Delicate highlights, SVG strokes, shimmer lines |
| `--rose-gold-champagne` | `#e9c5b5` | Warm champagne gradient end-stop |
| `--text-primary` | `#1f171a` | Crisp espresso-charcoal headings & body |
| `--text-secondary` | `#57484c` | Readable secondary copy |
| `--text-muted` | `#7a686d` | Metadata & dates |
| `--status-live` | `#22664c` | Live freshness pill & English-verified badge |

> **Contrast rule:** Never render small body text, nav links, or pill labels in light rose-gold (`#d9a197` / `#e9c5b5`) on white. Always use `--rose-gold-deep` (`#8f4b57`) or `--text-primary` (`#1f171a`).

### 2. `/jobs/` feed upgrades (`public/jobs/index.html`, `jobs.js`, `jobs.css`)

Expand the scaffolded role/channel/search filter bar once live data arrives:
- **Role filter buttons**: `All Roles`, `Personal Training`, `Group & Studio`, `Pilates & Yoga`, `CrossFit & Functional`, `Club & Wellness`, `Sports Coaching`.
- **Channel filter buttons**: `All Sources`, `Job Boards`, `Clubs & Studios`, `Small Adverts`, `Web Search`.
- **Employment filter dropdown/pills**: `All Types`, `Employed (Full/Part-time)`, `Freelance`, `Rent-a-Spot`, `Subbing / Cover`.
- **Vienna District selector**: `All Vienna`, `1010 Innere Stadt` through `1230 Liesing`, plus `District TBA`.
- **Sort control**: `Newest posted` vs. `Recently verified`.
- **URL query-param sync**: keep `?category=`, `?channel=`, `?type=`, `?district=`, and `?q=` in sync with `history.replaceState` so filtered searches can be bookmarked and shared.
- **Job card anatomy**:
  - Role pill, Source channel pill, District badge (`1010` etc.), and `EN verified` indicator (plus `German optional` where applicable)
  - Title linking directly to canonical `source_url` (`target="_blank" rel="noopener noreferrer"`)
  - Employer, employment type badge, compensation string (when stated), posted date
  - Optional neutral summary (only when Step 5 `summary` is verified)
  - `"Also seen on:"` secondary links when `alternate_urls` is non-empty
- **Honest states**:
  - Pre-launch (`items: []`, `publication_status: "pending_collector_setup"`)
  - Filtered empty state (`"No matches — try clearing a filter"`)
  - Stale-data warning when `last_successful_collection` is older than 48 hours
  - Partial-failure indicator when `sources_succeeded < sources_total` (never pretending a failed source meant zero jobs)
  - Feed fetch error state

### 3. `/clubs/` directory integration (`public/clubs/`)

- Cross-reference `public/jobs/jobs.json` by employer/domain to render live `"X open English roles"` badges linking to `./jobs/?q=<club_name>`.
- Keep club categories filterable (`Premium Clubs`, `Boutique Studios`, `Job Boards`, `Small Adverts & Unions`) plus Vienna District filtering.
- Include a prominent `"Submit an English Fitness Job or Studio"` card pointing to the repository's GitHub Issue Form / PR template (`jobs/submissions/template.json`).

### 4. Homepage (`public/index.html`, `landing.js`)

- Dynamically populate `#stat-jobs-count` and `#stat-clubs-count` from live JSON.
- Display the 5 freshest verified English Vienna jobs and 5 featured Vienna clubs/sources.
- Keep the 3 interactive rose-gold focus-area modals deep-linking into pre-filtered `/jobs/?category=...` pages.

### 5. Accessibility, security & mobile verification

- Escape all fetched JSON text with `escapeHtml()` and validate URLs with `safeUrl()` (`https:` only).
- Maintain `overflow-x: clip` on `html` and `body`, `header.js` hide-on-scroll behavior, compact horizontal-scroll mobile pill nav (`@media (max-width: 900px)`), and `font-size: 16px` on `.search-input` on mobile (prevents iOS Safari auto-zoom).
- Ensure full keyboard traversal (focus rings in `--rose-gold-deep`, `Escape` closing modals and restoring focus), `aria-pressed` on filter pills, and `aria-live="polite"` result counts.

## Acceptance criteria

- Zero XSS risks: hostile `<script>` / `javascript:` test fixtures in `jobs.json` render safely as escaped text / `#`.
- All filters, URL query-param deep links, stale/partial/error/empty states work locally and on GitHub Pages subpath (`/job-hub/`).
- Mobile check at 390px viewport confirms zero horizontal overflow, clean pill nav scrolling, and non-zooming search input.
- Contrast audit confirms all interactive text on white meets WCAG AA (`>= 4.5:1`).

## Handoff

Proceed to [Step 7: GitHub Actions Automation, Operations & Launch](./07-automation-operations-and-launch.md) to schedule automated collection, configure secrets, and finalize operational runbooks.
