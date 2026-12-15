/**
 * motion.js · Coreografía de scroll (Lenis + GSAP/ScrollTrigger) y micro-interacciones
 * Degradación progresiva: si las librerías no cargan o prefers-reduced-motion está activo,
 * todo el contenido permanece accesible y visible.
 */
(function () {
  const prefersReduced =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function initScrollProgress(lenisInstance) {
    const bar = document.querySelector(".scroll-progress__bar");
    const coord = document.querySelector(".vertical-rail__coord");

    function updateProgress() {
      const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const pct = Math.min(1, Math.max(0, window.scrollY / maxScroll));
      if (bar) {
        bar.style.transform = `scaleY(${pct.toFixed(4)})`;
      }
      if (coord) {
        coord.textContent = `${String(Math.round(pct * 100)).padStart(3, "0")}%`;
      }
    }

    if (lenisInstance) {
      lenisInstance.on("scroll", updateProgress);
    }
    window.addEventListener("scroll", updateProgress, { passive: true });
    updateProgress();
  }

  function initFloatingPreview() {
    const preview = document.getElementById("ticket-preview");
    const rows = document.querySelectorAll(".ticket-row[data-detail]");
    if (!preview || !rows.length) return;

    const canHover =
      window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    if (!canHover) return;

    const titleEl = preview.querySelector("[data-preview-title]");
    const detailEl = preview.querySelector("[data-preview-detail]");
    const stockEl = preview.querySelector("[data-preview-stock]");
    const maxEl = preview.querySelector("[data-preview-max]");

    let active = false;

    function movePreview(clientX, clientY) {
      const offsetX = 22;
      const offsetY = 22;
      const maxX = window.innerWidth - preview.offsetWidth - 58;
      const maxY = window.innerHeight - preview.offsetHeight - 16;
      const x = Math.min(Math.max(12, clientX + offsetX), Math.max(12, maxX));
      const y = Math.min(Math.max(64, clientY + offsetY), Math.max(64, maxY));
      preview.style.transform = `translate3d(${x}px, ${y}px, 0)`;
    }

    rows.forEach((row) => {
      row.addEventListener("mouseenter", (e) => {
        if (titleEl) titleEl.textContent = row.dataset.title || "";
        if (detailEl) detailEl.textContent = row.dataset.detail || "";
        if (stockEl) stockEl.textContent = row.dataset.stock || "";
        if (maxEl) maxEl.textContent = row.dataset.max || "";
        active = true;
        preview.classList.add("is-visible");
        movePreview(e.clientX, e.clientY);
      });

      row.addEventListener("mousemove", (e) => {
        if (active) movePreview(e.clientX, e.clientY);
      });

      row.addEventListener("mouseleave", () => {
        active = false;
        preview.classList.remove("is-visible");
      });
    });
  }

  function initMotion() {
    initFloatingPreview();

    if (prefersReduced) {
      initScrollProgress(null);
      return;
    }

    let lenis = null;
    const hasLenis = typeof window.Lenis === "function";
    const hasGsap = typeof window.gsap !== "undefined";
    const hasScrollTrigger = typeof window.ScrollTrigger !== "undefined";

    if (hasLenis) {
      lenis = new window.Lenis({
        duration: 1.05,
        easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
        smoothWheel: true,
        touchMultiplier: 1.5,
      });

      if (hasGsap && hasScrollTrigger) {
        window.gsap.registerPlugin(window.ScrollTrigger);
        lenis.on("scroll", window.ScrollTrigger.update);
        window.gsap.ticker.add((time) => {
          lenis.raf(time * 1000);
        });
        window.gsap.ticker.lagSmoothing(0);
      } else {
        function raf(time) {
          lenis.raf(time);
          requestAnimationFrame(raf);
        }
        requestAnimationFrame(raf);
      }

      // Navegación suave para anclas internas en la misma página
      document.querySelectorAll('a[href^="#"], a[href^="/#"]').forEach((link) => {
        link.addEventListener("click", (e) => {
          const href = link.getAttribute("href");
          const hash = href.startsWith("/#") ? href.slice(1) : href;
          const target = document.querySelector(hash);
          if (target) {
            e.preventDefault();
            lenis.scrollTo(target, { offset: -52 });
          }
        });
      });
    } else if (hasGsap && hasScrollTrigger) {
      window.gsap.registerPlugin(window.ScrollTrigger);
    }

    initScrollProgress(lenis);

    if (!hasGsap) return;
    document.documentElement.classList.add("js-motion");
    const gsap = window.gsap;

    // 1. Entrada limpia de titulares del Hero
    const heroLines = document.querySelectorAll("[data-hero-line]");
    if (heroLines.length) {
      gsap.from(heroLines, {
        yPercent: 105,
        opacity: 0,
        duration: 0.85,
        stagger: 0.09,
        ease: "power3.out",
        clearProps: "transform,opacity",
      });
    }

    if (!hasScrollTrigger) return;

    // 2. Parallax de collage / archivo por capas (data-speed)
    document.querySelectorAll("[data-speed]").forEach((el) => {
      const speed = parseFloat(el.dataset.speed || "0");
      if (!speed) return;

      gsap.to(el, {
        yPercent: speed * 100,
        ease: "none",
        scrollTrigger: {
          trigger: el.closest("section") || el,
          start: "top bottom",
          end: "bottom top",
          scrub: true,
        },
      });
    });

    // 3. Revelado editorial con clip-path (sin rebotes artificiales)
    document.querySelectorAll("[data-reveal]").forEach((el, index) => {
      gsap.from(el, {
        clipPath: "inset(0 0 100% 0)",
        y: 22,
        opacity: 0,
        duration: 0.72,
        delay: Math.min(index * 0.04, 0.2),
        ease: "power3.out",
        clearProps: "clipPath,transform,opacity",
        scrollTrigger: {
          trigger: el,
          start: "top 88%",
          once: true,
        },
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initMotion);
  } else {
    initMotion();
  }
})();
