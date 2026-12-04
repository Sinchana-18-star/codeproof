// Subtle reveal on scroll and count-up for numeric metrics.
// Respects prefers-reduced-motion.
(function () {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const revealed = document.querySelectorAll(".reveal");
  if (reduce || !("IntersectionObserver" in window)) {
    revealed.forEach((element) => element.classList.add("in"));
  } else {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("in");
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.08 });
    revealed.forEach((element, index) => {
      element.style.setProperty("--delay", `${Math.min(index, 5) * 60}ms`);
      observer.observe(element);
    });
  }

  document.querySelectorAll("[data-count]").forEach((element) => {
    const target = Number(element.dataset.count);
    const suffix = element.dataset.suffix ?? "%";
    if (reduce || !target) return;
    const started = performance.now();
    const duration = 900;
    const step = (now) => {
      const progress = Math.min(1, (now - started) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      element.textContent = `${Math.round(target * eased)}${suffix}`;
      if (progress < 1) requestAnimationFrame(step);
    };
    element.textContent = `0${suffix}`;
    requestAnimationFrame(step);
  });
})();
