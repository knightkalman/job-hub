# Job Hub Vienna — Source, Taxonomy, Privacy & Automation Policy

## 1. Mission & Strict Eligibility Rules

Every job published to `public/jobs/jobs.json` must pass all three deterministic gates:

1. **Language & No-Mandatory-German Gate (`jobs/filters/language.py`)**
   - Always hard-blocks mandatory-German clauses (e.g., `"fluent German"`, `"German required"`, `"sehr gute Deutschkenntnisse"`, `"Deutsch C1/B2"`, `"Deutsch in Wort und Schrift"`, `"Deutsch auf Muttersprachenniveau"`).
   - Accepts English-written postings (`language_detected: "en"`, `german_requirement: "none" | "optional" | "unknown"`).
   - Also accepts German-written Vienna fitness postings that do **not** state a mandatory German requirement (`language_detected: "de"`, `german_requirement: "optional" | "unknown"`, tagged `german_ad`), clearly badged in `/jobs/` alongside a one-click **"English only"** filter toggle. Strict English-only collection remains available via `--english-only`.
2. **Vienna, Austria only (`jobs/filters/location.py`)**
   - Requires a match on `Vienna`, `Wien`, postal codes `1010`–`1230`, or one of Vienna's 23 districts (`Innere Stadt` through `Liesing`).
   - Rejects US cities (`Vienna, VA`, `Vienna, Virginia`, `Vienna, WV/OH/GA/IL/ME`, `22180–22182`, `Fairfax County`).
   - Rejects other Austrian cities (`Graz`, `Salzburg`, `Innsbruck`, `Linz`, `Klagenfurt`, `Bregenz`, `St. Pölten`, `Wels`, `Villach`) unless Vienna/Wien is also explicitly a job location.
3. **Fitness, trainer & movement domain only (`jobs/filters/domain.py`)**
   - Assigns exactly one primary `role_category`:
     - `personal_training`: 1:1 personal trainers, private strength coaches, athletic performance coaches, hybrid PT based in Vienna.
     - `group_studio`: group fitness, HIIT, bootcamp, indoor cycling/spinning, barre, dance fitness, aqua fitness instructors.
     - `pilates_yoga`: Reformer Pilates, mat Pilates, Vinyasa/Hatha/Yin/hot yoga, breathwork & mobility instructors.
     - `crossfit_functional`: CrossFit L1/L2/L3 coaches, Hyrox/conditioning, Olympic weightlifting, kettlebell & calisthenics coaches.
     - `club_wellness`: gym floor trainers, international studio/club hosts, wellness/spa fitness coordinators, fitness studio managers.
     - `sports_coaching`: strength & conditioning, swimming, running, triathlon, climbing/bouldering, boxing/martial arts fitness, university/union movement coaches.
   - **Hard-blocked non-fitness false positives:**
     - Language teaching (`English trainer`, `Business English`, `language trainer`, `ESL`, `TEFL`, `TESOL`, `German teacher`, `Deutschtrainer`, `Sprachschule`)
     - Corporate / IT training (`IT trainer`, `SAP trainer`, `software trainer`, `sales trainer`, `leadership trainer`, `communication trainer`, `corporate trainer`, `Agile coach`, `Scrum Master`, `DevOps`)
     - AI / Animal / Misc (`AI trainer`, `LLM trainer`, `RLHF`, `data annotation`, `dog trainer`, `Hundetrainer`, `horse trainer`, `driving instructor`, `Fahrschule`, `flight instructor`)

## 2. Austrian Employment & Compensation Labels

| `employment_type` | Austrian / Vienna equivalents |
| --- | --- |
| `full_time` | Vollzeit, full-time employment (preserve KV minimum salary text in `compensation_raw`) |
| `part_time` | Teilzeit, Geringfügig, part-time employment |
| `freelance` | Freier Dienstnehmer, Selbstständig, Honorarbasis, independent contractor (add `sports_union_prae` tag for Übungsleiterpauschale / PRAE) |
| `rent_a_spot` | Rent-a-Spot, Flächenmiete, studio space rental (common at premium Vienna clubs) |
| `subbing` | Vertretung, cover teacher, class subbing |
| `internship` | Praktikum, trainee, apprenticeship |
| `unknown` | Contract type not stated in available metadata |

## 3. Compliance, `robots.txt` & Source Etiquette

- Fetch only documented public APIs, RSS/Atom feeds, public ATS endpoints (`Personio`, `Greenhouse`, `Lever`, `Workable`, `Recruitee`, `Join`, `Onlyfy`), WordPress REST endpoints, Schema.org `JobPosting` JSON-LD, and `robots.txt`-permitted career pages.
- Never circumvent logins, paywalls, CAPTCHAs, Cloudflare/anti-bot challenges, or rate limits.
- Respect `Retry-After` on HTTP `429`, stop immediately on `401`/`403`, cap response payloads at 5 MB, and use an honest identifying `User-Agent`:
  `JobHubVienna/1.0 (https://github.com/knightkalman/job-hub; compliant metadata aggregator)`.
- Store and display metadata, short neutral snippets (≤ 500 chars), and canonical HTTPS links back to original publishers. Never republish full job descriptions.

## 4. GDPR / DSGVO Data Minimization

Small adverts and community postings sometimes contain personal contact details. Before writing candidate state or `public/jobs/jobs.json`, `jobs.common.strip_pii()` redacts:

- Email addresses
- Austrian and international phone numbers (`+43`, `0043`, `0650`–`0699`, `01 ...`, generic intl numbers)
- WhatsApp/Telegram handles and direct chat links (`wa.me/...`, `t.me/...`)
- Private apartment door/floor indicators (`Stiege`, `Tür`, `Top`)

Candidates always contact employers through the original posting URL.

## 5. Retention, Expiry & Takedown Policy

- **Unseen expiry:** Listings unseen for more than **30 days** (or confirmed HTTP `404`/`410` or past `expires_at`) transition to `review_state: "expired"` and are excluded from `public/jobs/jobs.json`.
- **Expired state retention:** Expired records remain in private `.job-hub-state/candidates.json` for **60 days** so stale URLs are not re-added as brand new, then pruned.
- **Takedown blocklist (`jobs/takedown_blocklist.json`):** Upon an employer or poster takedown request, remove the record immediately from `public/jobs/jobs.json` and add its `item_id` (or canonical URL) to `jobs/takedown_blocklist.json`. All future pipeline runs enforce the blocklist automatically.

## 6. Antigravity Unattended Integration Decision Gate

- **Status:** `pending_secret` (deterministic fallback active).
- **Supported invocation path:** Official `google-antigravity` Python SDK (`Agent`, `LocalAgentConfig`) invoked inside `jobs/enricher.py` with `enabled_tools=[]`, `policy.deny_all()`, and strict JSON-schema structured output.
- **Credentials & billing:** Requires a maintainer-provisioned `ANTIGRAVITY_API_KEY`, `GEMINI_API_KEY`, or `GOOGLE_API_KEY` stored outside source control (GitHub Actions secret). No raw source dumps, unrelated repository files, or secrets are sent to the model.
- **Fallback guarantee:** When no secret is configured, `jobs/enricher.py` returns `skipped_unconfigured` with exit code `0`, and Steps 1–4 + 6–7 run completely in deterministic metadata-only mode.
