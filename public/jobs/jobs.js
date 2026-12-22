const CATEGORY_LABELS = {
  personal_training: "Personal Training",
  group_studio: "Group & Studio",
  pilates_yoga: "Pilates & Yoga",
  crossfit_functional: "CrossFit & Functional",
  club_wellness: "Club & Wellness",
  sports_coaching: "Sports Coaching",
};

const CHANNEL_LABELS = {
  job_board: "Job Board",
  club_direct: "Club Direct",
  small_advert: "Small Advert",
  search_engine: "Web Search",
  community_submission: "Community",
};

const EMPLOYMENT_LABELS = {
  full_time: "Full-time",
  part_time: "Part-time",
  freelance: "Freelance",
  rent_a_spot: "Rent-a-Spot",
  subbing: "Subbing / Cover",
  internship: "Internship",
  unknown: "",
};

const jobList = document.querySelector("#job-list");
const feedFreshness = document.querySelector("#feed-freshness");
const feedBanners = document.querySelector("#feed-banners");
const filterStatus = document.querySelector("#filter-status");
const searchInput = document.querySelector("#jobs-search");
const typeSelect = document.querySelector("#jobs-type");
const districtSelect = document.querySelector("#jobs-district");
const sortSelect = document.querySelector("#jobs-sort");
const langButtons = [...document.querySelectorAll("[data-lang]")];
const categoryButtons = [...document.querySelectorAll("[data-category]")];
const channelButtons = [...document.querySelectorAll("[data-channel]")];

const params = new URLSearchParams(window.location.search);
let jobs = [];
let publicationStatus = "unknown";
let selectedLang = params.get("lang") || "all";
let selectedCategory = params.get("category") || "all";
let selectedChannel = params.get("channel") || "all";
let selectedType = params.get("type") || "all";
let selectedDistrict = params.get("district") || "all";
let selectedSort = params.get("sort") || "en_first";
let searchQuery = params.get("q") || "";
let feedError = false;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function safeSourceUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

function displayDate(value, precision = "day", rawValue = null) {
  if (precision !== "day" || !value) {
    return rawValue || "Recent";
  }
  const date = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) {
    return rawValue || "Recent";
  }
  return new Intl.DateTimeFormat("en", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

function syncUrlParams() {
  const next = new URLSearchParams();
  if (selectedLang !== "all") next.set("lang", selectedLang);
  if (selectedCategory !== "all") next.set("category", selectedCategory);
  if (selectedChannel !== "all") next.set("channel", selectedChannel);
  if (selectedType !== "all") next.set("type", selectedType);
  if (selectedDistrict !== "all") next.set("district", selectedDistrict);
  if (selectedSort !== "en_first") next.set("sort", selectedSort);
  if (searchQuery.trim()) next.set("q", searchQuery.trim());
  const qs = next.toString();
  const target = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
  window.history.replaceState(null, "", target);
}

function updateLangButtonCounts() {
  const enCount = jobs.filter((j) => (j.language_detected || "en") === "en").length;
  const deCount = jobs.filter((j) => j.language_detected === "de").length;
  langButtons.forEach((btn) => {
    const val = btn.dataset.lang || "all";
    if (val === "all") btn.textContent = `All eligible (${jobs.length})`;
    else if (val === "en") btn.textContent = `English only (${enCount})`;
    else if (val === "de") btn.textContent = `German ad · no DE req. (${deCount})`;
  });
}

function syncControlStates() {
  langButtons.forEach((btn) => {
    const active = (btn.dataset.lang || "all") === selectedLang;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  categoryButtons.forEach((btn) => {
    const active = (btn.dataset.category || "all") === selectedCategory;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  channelButtons.forEach((btn) => {
    const active = (btn.dataset.channel || "all") === selectedChannel;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  if (searchInput && searchInput.value !== searchQuery) searchInput.value = searchQuery;
  if (typeSelect) typeSelect.value = selectedType;
  if (districtSelect) districtSelect.value = selectedDistrict;
  if (sortSelect) sortSelect.value = selectedSort;
}

function setFeedMessage({ label, heading, description, foot, ctaHref, ctaLabel }) {
  const cta = ctaHref
    ? `<a class="button button-primary" href="${escapeHtml(ctaHref)}">${escapeHtml(ctaLabel || "Explore")} <span aria-hidden="true">→</span></a>`
    : "";
  jobList.innerHTML = `
    <div class="feed-message">
      <p class="eyebrow">${escapeHtml(label)}</p>
      <h3>${escapeHtml(heading)}</h3>
      <p>${escapeHtml(description)}</p>
      ${cta}
      <div style="margin-top: 1rem;"><span class="editorial-index">${escapeHtml(foot)}</span></div>
    </div>
  `;
}

function matchesEmployment(item) {
  if (selectedType === "all") return true;
  if (selectedType === "employed") {
    return item.employment_type === "full_time" || item.employment_type === "part_time";
  }
  return item.employment_type === selectedType;
}

function matchesDistrict(item) {
  if (selectedDistrict === "all") return true;
  if (selectedDistrict === "tba") return !item.vienna_district;
  return item.vienna_district === selectedDistrict;
}

function renderJobs() {
  if (feedError) return;
  syncUrlParams();

  if (!jobs.length) {
    if (publicationStatus === "pending_collector_setup") {
      filterStatus.textContent = "Pre-launch scaffold: live collectors are pending setup.";
      setFeedMessage({
        label: "Pre-Launch Scaffold",
        heading: "No live postings collected yet.",
        description:
          "Job Hub Vienna keeps this feed honestly empty until the automated collectors are enabled. Browse our curated directory of Vienna clubs, boutique studios, and job boards below.",
        foot: "JOB HUB VIENNA / PENDING COLLECTOR SETUP",
        ctaHref: "../clubs/",
        ctaLabel: "Browse Clubs & Sources",
      });
    } else {
      filterStatus.textContent = "Latest collection succeeded with zero matching English Vienna fitness postings right now.";
      setFeedMessage({
        label: "Live Feed Checked",
        heading: "No eligible English Vienna fitness postings right now.",
        description:
          "Our active zero-secret sources were checked, and every German-only, non-Vienna, or non-fitness listing was filtered out automatically. Add API keys (Adzuna, Jooble, SerpApi, Brave) per docs/operations.md to widen coverage across job boards and web search.",
        foot: "JOB HUB VIENNA / ZERO-FABRICATION GUARANTEE",
        ctaHref: "../clubs/",
        ctaLabel: "Apply Directly to Vienna Clubs",
      });
    }
    return;
  }

  const q = searchQuery.trim().toLowerCase();
  const visible = jobs
    .filter((item) => {
      const itemLang = item.language_detected || "en";
      if (selectedLang !== "all" && itemLang !== selectedLang) return false;
      if (selectedCategory !== "all" && item.role_category !== selectedCategory) return false;
      if (selectedChannel !== "all" && item.source_channel !== selectedChannel) return false;
      if (!matchesEmployment(item)) return false;
      if (!matchesDistrict(item)) return false;
      if (!q) return true;
      const hay = `${item.title || ""} ${item.employer || ""} ${item.vienna_district || ""} ${item.compensation_raw || ""} ${item.summary || ""} ${item.snippet || ""} ${item.source_id || ""} ${item.source_url || ""} ${(item.tags || []).join(" ")}`.toLowerCase();
      return hay.includes(q);
    })
    .sort((a, b) => {
      if (selectedSort === "en_first") {
        const aEn = (a.language_detected || "en") === "en" ? 0 : 1;
        const bEn = (b.language_detected || "en") === "en" ? 0 : 1;
        if (aEn !== bEn) return aEn - bEn;
      }
      if (selectedSort === "verified") {
        return (b.last_seen_at || "").localeCompare(a.last_seen_at || "");
      }
      const dateA = a.posted_date || (a.last_seen_at || "").slice(0, 10);
      const dateB = b.posted_date || (b.last_seen_at || "").slice(0, 10);
      const cmp = dateB.localeCompare(dateA);
      if (cmp !== 0) return cmp;
      return (b.last_seen_at || "").localeCompare(a.last_seen_at || "");
    });

  filterStatus.textContent = `Showing ${visible.length} fitness jobs in Vienna.`;

  if (!visible.length) {
    setFeedMessage({
      label: "No matches",
      heading: "No Vienna fitness jobs match this filter.",
      description: "Try selecting another role, channel, district, or clearing the search box.",
      foot: "JOB HUB VIENNA / JOBS",
    });
    return;
  }

  jobList.innerHTML = visible
    .map((item) => {
      const href = safeSourceUrl(item.source_url) || "#";
      const catLabel = CATEGORY_LABELS[item.role_category] || item.role_category || "Fitness";
      const chLabel = CHANNEL_LABELS[item.source_channel] || item.source_channel || "Source";
      const empLabel = EMPLOYMENT_LABELS[item.employment_type] || "";
      const dateStr = displayDate(item.posted_date, item.posted_date_precision, item.posted_date_raw);
      const tags = (item.tags || [])
        .filter((t) => !["english_primary", "english_verified", "german_ad", "no_mandatory_german_stated"].includes(t))
        .slice(0, 4);
      const summary = item.summary || item.snippet || "";
      const alts = Array.isArray(item.alternate_urls)
        ? item.alternate_urls
            .map((a) => {
              const altHref = safeSourceUrl(a.url);
              if (!altHref) return "";
              return `<a href="${escapeHtml(altHref)}" target="_blank" rel="noopener noreferrer">${escapeHtml(CHANNEL_LABELS[a.source_channel] || a.source_id)}</a>`;
            })
            .filter(Boolean)
        : [];

      const isGermanAd = item.language_detected === "de";
      const langBadge = isGermanAd
        ? `<span class="job-badge is-de">${item.german_requirement === "optional" ? "DE ad · DE opt." : "DE ad · No DE req."}</span>`
        : item.german_requirement === "optional"
          ? `<span class="job-badge is-en">EN · DE opt.</span>`
          : item.german_requirement === "none" && item.review_state !== "needs_review"
            ? `<span class="job-badge is-en">EN · No German</span>`
            : `<span class="job-badge is-channel">EN · DE unconfirmed</span>`;

      return `
        <article class="job-card">
          <div>
            <div class="job-meta-top">
              <div style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                <span class="job-badge">${escapeHtml(catLabel)}</span>
                <span class="job-badge is-channel">${escapeHtml(chLabel)}</span>
                ${langBadge}
              </div>
              <span class="job-date">${escapeHtml(dateStr)}</span>
            </div>
            <h3 class="job-title">
              <a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)}</a>
            </h3>
            <p class="job-employer">
              ${escapeHtml(item.employer || "Employer")}${item.vienna_district ? ` · ${escapeHtml(item.vienna_district)} Vienna` : " · Vienna"}
            </p>
            ${(empLabel || item.compensation_raw) ? `
              <div class="job-meta-pills">
                ${empLabel ? `<span class="job-badge is-channel">${escapeHtml(empLabel)}</span>` : ""}
                ${item.compensation_raw ? `<span class="job-badge">${escapeHtml(item.compensation_raw)}</span>` : ""}
              </div>` : ""}
            ${summary ? `<p class="job-summary">${escapeHtml(summary)}</p>` : ""}
          </div>
          ${tags.length ? `<div class="job-tags">${tags.map((t) => `<span class="job-tag">#${escapeHtml(t)}</span>`).join("")}</div>` : ""}
          ${alts.length ? `<div class="job-alt-sources"><span>Also seen on:</span>${alts.join(" · ")}</div>` : ""}
          <a class="job-link" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">
            View original posting <span aria-hidden="true">→</span>
          </a>
        </article>
      `;
    })
    .join("");
}

function renderBanners(data) {
  if (!feedBanners) return;
  const msgs = [];
  if (data.last_successful_collection) {
    const ageHours = (Date.now() - Date.parse(data.last_successful_collection)) / 36e5;
    if (Number.isFinite(ageHours) && ageHours > 96) {
      msgs.push(`Heads up: feed data was last refreshed ${Math.floor(ageHours)} hours ago.`);
    }
  }
  if (data.collection_status === "partial" && data.sources_total > data.sources_succeeded) {
    msgs.push(
      `Partial run: ${data.sources_succeeded}/${data.sources_total} active sources responded. Some clubs or boards may be temporarily unavailable.`
    );
  }
  if (msgs.length) {
    feedBanners.innerHTML = msgs.map((m) => `<div class="feed-banner" role="status">${escapeHtml(m)}</div>`).join("");
    feedBanners.hidden = false;
  } else {
    feedBanners.hidden = true;
    feedBanners.innerHTML = "";
  }
}

async function loadJobs() {
  syncControlStates();
  try {
    const res = await fetch("./jobs.json");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    jobs = Array.isArray(data.items) ? data.items : [];
    publicationStatus = data.publication_status || "unknown";
    if (data.last_successful_collection) {
      const updated = new Date(data.last_successful_collection).toUTCString();
      feedFreshness.textContent = `${jobs.length} roles · Updated ${updated}`;
      feedFreshness.classList.add("is-live");
    } else {
      feedFreshness.textContent = "Pre-launch · Collectors pending setup";
    }
    renderBanners(data);
    updateLangButtonCounts();
    jobList.setAttribute("aria-busy", "false");
    renderJobs();
  } catch (err) {
    feedError = true;
    jobList.setAttribute("aria-busy", "false");
    feedFreshness.textContent = "Feed status: unavailable";
    setFeedMessage({
      label: "Feed error",
      heading: "Unable to load Vienna job feed.",
      description: String(err),
      foot: "JOB HUB VIENNA / JOBS",
    });
  }
}

langButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedLang = btn.dataset.lang || "all";
    syncControlStates();
    renderJobs();
  });
});

categoryButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedCategory = btn.dataset.category || "all";
    syncControlStates();
    renderJobs();
  });
});

channelButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedChannel = btn.dataset.channel || "all";
    syncControlStates();
    renderJobs();
  });
});

if (typeSelect) {
  typeSelect.addEventListener("change", (e) => {
    selectedType = e.target.value || "all";
    renderJobs();
  });
}

if (districtSelect) {
  districtSelect.addEventListener("change", (e) => {
    selectedDistrict = e.target.value || "all";
    renderJobs();
  });
}

if (sortSelect) {
  sortSelect.addEventListener("change", (e) => {
    selectedSort = e.target.value || "posted";
    renderJobs();
  });
}

if (searchInput) {
  searchInput.addEventListener("input", (e) => {
    searchQuery = e.target.value || "";
    renderJobs();
  });
}

document.addEventListener("DOMContentLoaded", loadJobs);
