const CATEGORY_LABELS = {
  personal_training: "Personal Training",
  group_studio: "Group & Studio",
  pilates_yoga: "Pilates & Yoga",
  crossfit_functional: "CrossFit & Functional",
  club_wellness: "Club & Wellness",
  sports_coaching: "Sports Coaching",
};

const CHANNEL_LABELS = {
  club_direct: "Club Direct",
  boutique_studio: "Boutique Studio",
  job_board: "Job Board",
  small_advert: "Small Advert",
  search_engine: "Web Search",
  community_submission: "Community",
};

const AREA_DETAILS = {
  "personal-training": {
    kicker: "01 / PERSONAL & STRENGTH TRAINING",
    title: "Personal Training & Strength Coaching in Vienna",
    image: "./images/personal-training.svg",
    imageAlt: "Minimal white and rose-gold geometric barbell and pulse illustration",
    summary:
      "Vienna's international expat and corporate community fuels strong demand for English-speaking personal trainers — both as employed club staff and as independent freelancers renting floor space.",
    points: [
      "Rent-a-Spot agreements are common at premium chains like Holmes Place and John Harris, letting you train private clients under an established brand.",
      "Keep international credentials handy (REPs / EREPs, NASM, ACE, or Austrian B-Lizenz plus current CPR/AED).",
      "We filter out non-fitness false positives such as Business English, IT/SAP, AI, and dog trainers automatically.",
    ],
    links: [
      { label: "Filter Personal Training Jobs", href: "./jobs/?category=personal_training", primary: true },
      { label: "Explore CrossFit & Functional", href: "./jobs/?category=crossfit_functional" },
      { label: "Browse Vienna Clubs", href: "./clubs/" },
    ],
  },
  "studio-movement": {
    kicker: "02 / STUDIO & MOVEMENT",
    title: "Pilates, Yoga & Group Studio Roles",
    image: "./images/studio-movement.svg",
    imageAlt: "Minimal white and rose-gold orbital rings representing Pilates, yoga, and flow",
    summary:
      "Boutique studios across 1010, 1030, 1060, 1070, and 1190 frequently run classes exclusively in English or in bilingual English/German formats — making English fluency a primary asset.",
    points: [
      "Reformer Pilates, hot Pilates, barre, Vinyasa yoga, and indoor cycling studios hire both permanent instructors and regular cover/sub teachers.",
      "Many boutique openings are announced directly on studio websites or community boards before ever reaching mainstream job portals.",
      "Always link an intro reel or class preview when applying directly to studio managers.",
    ],
    links: [
      { label: "Filter Pilates & Yoga Jobs", href: "./jobs/?category=pilates_yoga", primary: true },
      { label: "Filter Group & Studio Jobs", href: "./jobs/?category=group_studio" },
      { label: "See Boutique Studios", href: "./clubs/" },
    ],
  },
  "clubs-wellness": {
    kicker: "03 / CLUBS, HOSPITALITY & UNIONS",
    title: "Clubs, Studio Hosts & Sports Associations",
    image: "./images/clubs-wellness.svg",
    imageAlt: "Minimal white and rose-gold architectural arches symbolizing Vienna clubs and studios",
    summary:
      "Beyond floor coaching, international health clubs, 5-star hotel spas, climbing gyms, and university sports programs recruit English-fluent hosts, coordinators, and movement coaches.",
    points: [
      "Studio host and member-experience roles often value polished English hospitality alongside genuine fitness enthusiasm.",
      "USI Wien and SPORTUNION Wien regularly recruit course leaders and honorarium coaches (Übungsleiterpauschale / PRAE).",
      "We verify job descriptions carefully so English-titled ads that hide mandatory C1 German requirements are filtered out.",
    ],
    links: [
      { label: "Filter Club & Wellness Jobs", href: "./jobs/?category=club_wellness", primary: true },
      { label: "View All Tracked Sources", href: "./clubs/" },
      { label: "Read Our Mission", href: "./mission/" },
    ],
  },
};

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function safeUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : "#";
  } catch {
    return "#";
  }
}

async function loadHomePreviews() {
  const jobsContainer = document.querySelector("#home-jobs-preview");
  const clubsContainer = document.querySelector("#home-clubs-preview");
  const jobsCountEl = document.querySelector("#stat-jobs-count");
  const clubsCountEl = document.querySelector("#stat-clubs-count");

  try {
    const res = await fetch("./jobs/jobs.json");
    if (res.ok) {
      const data = await res.json();
      const items = Array.isArray(data.items) ? data.items : [];
      if (jobsCountEl) {
        jobsCountEl.textContent = String(items.length);
      }
      if (jobsContainer) {
        if (!items.length) {
          const checkedNote = data.last_successful_collection
            ? `Last checked ${new Date(data.last_successful_collection).toUTCString()} (${data.sources_succeeded}/${data.sources_total} active sources). Zero-fabrication guarantee: listings appear only when verified English fitness roles in Vienna are open.`
            : "Once scheduled collectors run, verified English fitness roles in Vienna will appear here automatically.";
          jobsContainer.innerHTML = `
            <div class="live-empty-box">
              <strong>${data.last_successful_collection ? "Live sources checked — no open English matches right now." : "Live collectors are queued next."}</strong>
              ${escapeHtml(checkedNote)}
              <div><a href="./clubs/">Browse tracked Vienna clubs &amp; boards →</a></div>
            </div>`;
        } else {
          const ordered = [...items].sort((a, b) => {
            const aEn = (a.language_detected || "en") === "en" ? 0 : 1;
            const bEn = (b.language_detected || "en") === "en" ? 0 : 1;
            return aEn - bEn;
          });
          jobsContainer.innerHTML = ordered
            .slice(0, 5)
            .map(
              (item) => `
            <a class="live-item" href="${escapeHtml(safeUrl(item.source_url))}" target="_blank" rel="noopener noreferrer">
              <div class="live-item-meta">
                <span>${escapeHtml(CATEGORY_LABELS[item.role_category] || item.role_category || "Fitness")} · ${item.language_detected === "de" ? "DE ad" : "EN"}</span>
                <span>${escapeHtml(item.vienna_district ? `${item.vienna_district} Vienna` : item.posted_date_raw || item.posted_date || "Vienna")}</span>
              </div>
              <p class="live-item-title">${escapeHtml(item.title)}</p>
              <p class="live-item-sub">${escapeHtml(item.employer || "Employer")}</p>
            </a>`
            )
            .join("");
        }
      }
    }
  } catch {
    if (jobsContainer) {
      jobsContainer.innerHTML = `<p class="live-item-sub">Unable to load job preview.</p>`;
    }
  }

  try {
    const res = await fetch("./clubs/clubs.json");
    if (res.ok) {
      const data = await res.json();
      const items = Array.isArray(data.items) ? data.items : [];
      if (clubsCountEl && items.length > 0) {
        clubsCountEl.textContent = String(items.length);
      }
      if (clubsContainer) {
        clubsContainer.innerHTML = items
          .slice(0, 5)
          .map(
            (club) => `
          <a class="live-item" href="${escapeHtml(safeUrl(club.url))}" target="_blank" rel="noopener noreferrer">
            <div class="live-item-meta">
              <span>${escapeHtml(CHANNEL_LABELS[club.type] || club.type || "Source")}</span>
              <span>${escapeHtml(club.district || "Vienna")}</span>
            </div>
            <p class="live-item-title">${escapeHtml(club.name)}</p>
            <p class="live-item-sub">${escapeHtml(club.note || "")}</p>
          </a>`
          )
          .join("");
      }
    }
  } catch {
    if (clubsContainer) {
      clubsContainer.innerHTML = `<p class="live-item-sub">Unable to load clubs directory.</p>`;
    }
  }
}

function setupAreaModals() {
  const modal = document.querySelector("#area-modal");
  if (!modal) return;

  const imgEl = document.querySelector("#area-modal-img");
  const kickerEl = document.querySelector("#area-modal-kicker");
  const titleEl = document.querySelector("#area-modal-title");
  const summaryEl = document.querySelector("#area-modal-summary");
  const pointsEl = document.querySelector("#area-modal-points");
  const linksEl = document.querySelector("#area-modal-links");
  const closeBtn = modal.querySelector(".area-modal-close");
  const cards = [...document.querySelectorAll(".rose-card[data-area]")];
  let lastTrigger = null;

  function openModal(areaKey, triggerEl) {
    const info = AREA_DETAILS[areaKey];
    if (!info) return;
    lastTrigger = triggerEl || null;

    imgEl.src = info.image;
    imgEl.alt = info.imageAlt;
    kickerEl.textContent = info.kicker;
    titleEl.textContent = info.title;
    summaryEl.textContent = info.summary;
    pointsEl.innerHTML = info.points.map((pt) => `<li>${escapeHtml(pt)}</li>`).join("");
    linksEl.innerHTML = info.links
      .map((lnk) => {
        const attrs = lnk.external ? ` target="_blank" rel="noopener noreferrer"` : "";
        const cls = lnk.primary ? "area-modal-link is-primary" : "area-modal-link";
        return `<a class="${cls}" href="${escapeHtml(lnk.href)}"${attrs}>${escapeHtml(lnk.label)} <span aria-hidden="true">→</span></a>`;
      })
      .join("");

    modal.hidden = false;
    document.body.style.overflow = "hidden";
    if (closeBtn) closeBtn.focus();
  }

  function closeModal() {
    if (modal.hidden) return;
    modal.hidden = true;
    document.body.style.overflow = "";
    if (lastTrigger && typeof lastTrigger.focus === "function") {
      lastTrigger.focus();
    }
  }

  cards.forEach((card) => {
    card.addEventListener("click", () => openModal(card.dataset.area, card));
    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openModal(card.dataset.area, card);
      }
    });
  });

  modal.querySelectorAll("[data-close-modal]").forEach((el) => {
    el.addEventListener("click", closeModal);
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) {
      closeModal();
    }
  });
}

function initHomePage() {
  loadHomePreviews();
  setupAreaModals();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initHomePage);
} else {
  initHomePage();
}
