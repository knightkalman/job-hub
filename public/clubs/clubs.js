const TYPE_LABELS = {
  club_direct: "Premium Club",
  boutique_studio: "Boutique Studio",
  job_board: "Job Board",
  small_advert: "Small Adverts & Unions",
};

const clubsList = document.querySelector("#clubs-list");
const clubsFreshness = document.querySelector("#clubs-freshness");
const clubsStatus = document.querySelector("#clubs-status");
const searchInput = document.querySelector("#clubs-search");
const typeButtons = [...document.querySelectorAll("[data-type]")];

let clubs = [];
let openJobs = [];
let selectedType = "all";
let searchQuery = "";
let loadError = false;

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

function hostOf(urlValue) {
  try {
    return new URL(urlValue).hostname.toLowerCase().replace(/^www\./, "");
  } catch {
    return "";
  }
}

function countOpenRolesForClub(club) {
  const clubHost = hostOf(club.url);
  const nameKey = (club.name || "").toLowerCase().split(" ")[0];
  return openJobs.filter((job) => {
    if (clubHost && hostOf(job.source_url) === clubHost) return true;
    if (nameKey && nameKey.length >= 4 && (job.employer || "").toLowerCase().includes(nameKey)) {
      return true;
    }
    return false;
  }).length;
}

function setMessage({ label, heading, description, foot }) {
  clubsList.innerHTML = `
    <div class="feed-message">
      <p class="eyebrow">${escapeHtml(label)}</p>
      <h3>${escapeHtml(heading)}</h3>
      <p>${escapeHtml(description)}</p>
      <div style="margin-top: 1rem;"><span class="editorial-index">${escapeHtml(foot)}</span></div>
    </div>
  `;
}

function renderClubs() {
  if (loadError) return;

  const q = searchQuery.trim().toLowerCase();
  const visible = clubs.filter((club) => {
    const typeOk = selectedType === "all" || club.type === selectedType;
    if (!typeOk) return false;
    if (!q) return true;
    const hay = `${club.name || ""} ${club.district || ""} ${club.note || ""} ${(club.tags || []).join(" ")}`.toLowerCase();
    return hay.includes(q);
  });

  clubsStatus.textContent = `Showing ${visible.length} Vienna clubs and job sources.`;

  if (!visible.length) {
    setMessage({
      label: "No matches",
      heading: "No clubs or sources match this filter.",
      description: "Try selecting another source type or clearing the search box.",
      foot: "JOB HUB VIENNA / CLUBS & SOURCES",
    });
    return;
  }

  clubsList.innerHTML = visible
    .map((club) => {
      const href = safeSourceUrl(club.url) || "#";
      const label = TYPE_LABELS[club.type] || club.type || "Source";
      const tags = (club.tags || []).slice(0, 4);
      const roleCount = countOpenRolesForClub(club);
      const roleBadge = roleCount > 0
        ? `<a class="job-badge is-en" href="../jobs/?q=${encodeURIComponent(club.name)}">${roleCount} open ${roleCount === 1 ? "role" : "roles"}</a>`
        : "";
      return `
        <article class="job-card">
          <div>
            <div class="job-meta-top">
              <div style="display:flex;gap:0.4rem;flex-wrap:wrap;align-items:center;">
                <span class="club-type-badge" data-type="${escapeHtml(club.type || "club_direct")}">${escapeHtml(label)}</span>
                ${roleBadge}
              </div>
              <span class="job-date">${escapeHtml(club.district || "Vienna")}</span>
            </div>
            <h3 class="job-title">
              <a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(club.name)}</a>
            </h3>
            ${club.note ? `<p class="club-note">${escapeHtml(club.note)}</p>` : ""}
          </div>
          ${tags.length ? `<div class="job-tags">${tags.map((t) => `<span class="job-tag">#${escapeHtml(t)}</span>`).join("")}</div>` : ""}
          <a class="job-link" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">
            Open official page <span aria-hidden="true">→</span>
          </a>
        </article>
      `;
    })
    .join("");
}

async function loadClubs() {
  try {
    const [clubsRes, jobsRes] = await Promise.all([
      fetch("./clubs.json"),
      fetch("../jobs/jobs.json").catch(() => null),
    ]);
    if (!clubsRes.ok) throw new Error(`HTTP ${clubsRes.status}`);
    const data = await clubsRes.json();
    clubs = Array.isArray(data.items) ? data.items : [];
    if (jobsRes && jobsRes.ok) {
      const jobsData = await jobsRes.json();
      openJobs = Array.isArray(jobsData.items) ? jobsData.items : [];
    }
    clubsFreshness.textContent = `${clubs.length} verified sources · Updated ${data.updated_at || "Dec 2026"}`;
    clubsFreshness.classList.add("is-live");
    clubsList.setAttribute("aria-busy", "false");
    renderClubs();
  } catch (err) {
    loadError = true;
    clubsList.setAttribute("aria-busy", "false");
    clubsFreshness.textContent = "Directory status: unavailable";
    setMessage({
      label: "Load error",
      heading: "Unable to load clubs directory.",
      description: String(err),
      foot: "JOB HUB VIENNA / CLUBS & SOURCES",
    });
  }
}

typeButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    selectedType = btn.dataset.type || "all";
    typeButtons.forEach((b) => {
      const active = b === btn;
      b.classList.toggle("is-active", active);
      b.setAttribute("aria-pressed", String(active));
    });
    renderClubs();
  });
});

if (searchInput) {
  searchInput.addEventListener("input", (e) => {
    searchQuery = e.target.value || "";
    renderClubs();
  });
}

document.addEventListener("DOMContentLoaded", loadClubs);
