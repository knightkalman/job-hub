(() => {
  const header = document.querySelector(".site-header");
  if (!header) return;

  const getScrollY = () => {
    const raw =
      window.scrollY ||
      window.pageYOffset ||
      document.documentElement.scrollTop ||
      document.body.scrollTop ||
      0;
    const maxScroll = Math.max(
      0,
      document.documentElement.scrollHeight - window.innerHeight
    );
    return Math.min(Math.max(0, raw), maxScroll);
  };

  let lastScrollY = getScrollY();
  let ticking = false;
  const TOP_THRESHOLD = 48;
  const DELTA_THRESHOLD = 4;

  function updateHeader() {
    const currentY = getScrollY();
    const delta = currentY - lastScrollY;
    const atBottom =
      currentY > TOP_THRESHOLD &&
      currentY + window.innerHeight >= document.documentElement.scrollHeight - 20;

    if (currentY <= TOP_THRESHOLD) {
      header.classList.remove("is-hidden");
      lastScrollY = currentY;
    } else if (Math.abs(delta) >= DELTA_THRESHOLD) {
      if (delta > 0) {
        header.classList.add("is-hidden");
      } else if (!atBottom) {
        header.classList.remove("is-hidden");
      }
      lastScrollY = currentY;
    }

    ticking = false;
  }

  function onScroll() {
    if (!ticking) {
      window.requestAnimationFrame(updateHeader);
      ticking = true;
    }
  }

  window.addEventListener("scroll", onScroll, { passive: true });
  document.addEventListener("scroll", onScroll, { passive: true });

  header.addEventListener("focusin", () => {
    header.classList.remove("is-hidden");
  });
})();
