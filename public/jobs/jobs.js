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

const jobList = document.querySelector("#job-list");
const feedFreshness = document.querySelector("#feed-freshness");
const filterStatus = document.querySelector("#filter-status");
const searchInput = document.querySelector("#jobs-search");
const categoryButtons = [...document.querySelectorAll("[data-category]")];
const channelButtons = [...document.querySelectorAll("[data-channel]")];

const params = new URLSearchParams(window.location.search);
let jobs = [];
let publicationStatus = "unknown";
let selectedCategory = params.get("category") || "all";
let selectedChannel = params.get("channel") || "all";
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

function syncButtonStates() {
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
  if (searchInput && searchInput.value !== searchQuery) {
    searchInput.value = searchQuery;
  }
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

function renderJobs() {
  if (feedError) return;

  if (!jobs.length && publicationStatus === "pending_collector_setup") {
    filterStatus.textContent = "Pre-launch scaffold: live collectors are pending setup.";
    setFeedMessage({
      label: "Pre-Launch Scaffold",
      heading: "No live postings collected yet.",
      description:
        "Job Hub Vienna keeps this feed honestly empty until the multi-channel collectors, English-only verifier, and Vienna location filter described in /plan/ are enabled. In the meantime, browse our curated directory of Vienna clubs, boutique studios, and job boards.",
      foot: "JOB HUB VIENNA / PENDING COLLECTOR SETUP",
      ctaHref: "../clubs/",
      ctaLabel: "Browse Clubs & Sources",
    });
    return;
  }

  const q = searchQuery.trim().toLowerCase();
  const visible = jobs.filter((item) => {
    const catOk = selectedCategory === "all" || item.role_category === selectedCategory;
    const chOk = selectedChannel === "all" || item.source_channel === selectedChannel;
    if (!catOk || !chOk) return false;
    if (!q) return true;
    const hay = `${item.title || ""} ${item.employer || ""} ${item.vienna_district || ""} ${item.compensation_raw || ""} ${(item.tags || []).join(" ")}`.toLowerCase();
    return hay.includes(q);
  });

  filterStatus.textContent = `Showing ${visible.length} English fitness jobs in Vienna.`;

  if (!visible.length) {
    setFeedMessage({
      label: "No matches",
      heading: "No Vienna fitness jobs match this filter.",
      description: "Try selecting another role category, channel, or clearing the search box.",
      foot: "JOB HUB VIENNA / JOBS",
    });
    return;
  }

  jobList.innerHTML = visible
    .map((item) => {
      const href = safeSourceUrl(item.source_url) || "#";
      const catLabel = CATEGORY_LABELS[item.role_category] || item.role_category || "Fitness";
      const chLabel = CHANNEL_LABELS[item.source_channel] || item.source_channel || "Source";
      const dateStr = displayDate(item.posted_date, item.posted_date_precision, item.posted_date_raw);
      const tags = (item.tags || []).slice(0, 4);
      const summary = item.summary || item.snippet || "";

      return `
        <article class="job-card">
          <div>
            <div class="job-meta-top">
              <div style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                <span class="job-badge">${escapeHtml(catLabel)}</span>
                <span class="job-badge is-channel">${escapeHtml(chLabel)}</span>
                <span class="job-badge is-en">EN</span>
              </div>
              <span class="job-date">${escapeHtml(dateStr)}</span>
            </div>
            <h3 class="job-title">
              <a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)}</a>
            </h3>
            <p class="job-employer">
              ${escapeHtml(item.employer || "Employer")}${item.vienna_district ? ` · ${escapeHtml(item.vienna_district)} Vienna` : " · Vienna"}
            </p>
            ${summary ? `<p class="job-summary">${escapeHtml(summary)}</p>` : ""}
          </div>
          ${tags.length ? `<div class="job-tags">${tags.map((t) => `<span class="job-tag">#${escapeHtml(t)}</span>`).join("")}</div>` : ""}
          <a class="job-link" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">
            View original posting <span aria-hidden="true">→</span>
          </a>
        </article>
      `;
    })
    .join("");
}

async function loadJobs() {
  syncButtonStates();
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

categoryButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedCategory = btn.dataset.category || "all";
    syncButtonStates();
    renderJobs();
  });
});

channelButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedChannel = btn.dataset.channel || "all";
    syncButtonStates();
    renderJobs();
  });
});

if (searchInput) {
  searchInput.addEventListener("input", (e) => {
    searchQuery = e.target.value || "";
    renderJobs();
  });
}

document.addEventListener("DOMContentLoaded", loadJobs);
