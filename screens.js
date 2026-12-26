/* The next version on the product page: a stage that turns its own pages, and every other picture by kind, rising
   as it comes into view. Everything stands still for people who ask for less motion, and one button stops it for anyone. */
(function () {
  var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var root = document.querySelector("[data-next-version]");

  // every picture is on the page: the bar goes to a kind and says which one is on show
  function pages() {
    var home = document.querySelector("[data-designs]");
    if (!home) return;
    var strip = home.querySelector(".plans-tabs");
    var links = Array.prototype.slice.call(strip.querySelectorAll("[data-family]"));
    var parts = Array.prototype.slice.call(home.querySelectorAll("[data-plans]"));
    var now = -1, due = false;
    function look() {
      due = false;
      var line = strip.getBoundingClientRect().bottom + window.innerHeight * 0.3, at = 0;
      parts.forEach(function (part, n) { if (part.getBoundingClientRect().top <= line) at = n; });
      if (at === now) return;
      now = at;
      links.forEach(function (link, n) {
        link.classList.toggle("is-on", n === at);
        if (n === at) link.setAttribute("aria-current", "true"); else link.removeAttribute("aria-current");
      });
      strip.scrollTo({ left: links[at].offsetLeft - (strip.clientWidth - links[at].offsetWidth) / 2, behavior: calm ? "auto" : "smooth" });
    }
    links.forEach(function (link, n) {
      link.addEventListener("click", function (event) {
        event.preventDefault();
        parts[n].scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
      });
    });
    window.addEventListener("scroll", function () { if (!due) { due = true; window.requestAnimationFrame(look); } }, { passive: true });
    window.addEventListener("resize", look);
    look();

    if (calm || !("IntersectionObserver" in window)) return;
    var watch = new IntersectionObserver(function (seen) {
      var turn = 0;
      seen.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.style.transitionDelay = Math.min(turn++, 5) * 60 + "ms";
        entry.target.classList.add("has-risen");
        watch.unobserve(entry.target);
      });
    }, { rootMargin: "160px 0px 160px 0px" });
    home.querySelectorAll(".plan").forEach(function (card) { card.classList.add("rises"); watch.observe(card); });
  }
  pages();
  if (!root) return;

  var HOLD = 6500;
  var slides = Array.prototype.slice.call(root.querySelectorAll(".next-slide"));
  var tabs = Array.prototype.slice.call(root.querySelectorAll("[data-next]"));
  var strip = root.querySelector(".next-tabs");
  var frame = root.querySelector(".next-frame");
  var say = root.querySelector("[data-next-say]");
  var pause = root.querySelector("[data-next-pause]");
  var at = 0, timer = 0, stopped = calm, inView = false, held = false;

  function load(i) {
    var img = slides[i % slides.length];
    if (img.hasAttribute("data-src")) { img.src = img.getAttribute("data-src"); img.removeAttribute("data-src"); }
    return img;
  }
  function show(i) {
    at = i % slides.length;
    var img = load(at);
    slides.forEach(function (s, n) { s.classList.toggle("is-on", n === at); });
    tabs.forEach(function (t, n) { t.classList.toggle("is-on", n === at); t.setAttribute("aria-pressed", n === at ? "true" : "false"); });
    var tab = tabs[at];
    strip.scrollTo({ left: tab.offsetLeft - (strip.clientWidth - tab.offsetWidth) / 2, behavior: calm ? "auto" : "smooth" });
    say.textContent = img.getAttribute("data-say");
    if (inView) load(at + 1);
  }
  function run() {
    window.clearTimeout(timer);
    var on = !stopped && inView && !held && !document.hidden;
    root.classList.toggle("is-running", on);
    if (on) timer = window.setTimeout(function () { show(at + 1); run(); }, HOLD);
  }
  tabs.forEach(function (tab, n) { tab.addEventListener("click", function () { show(n); run(); }); });
  frame.addEventListener("mouseenter", function () { held = true; run(); });
  frame.addEventListener("mouseleave", function () { held = false; run(); });
  document.addEventListener("visibilitychange", run);

  if (!calm) {
    root.classList.add("is-moving");
    pause.addEventListener("click", function () {
      stopped = !stopped;
      root.classList.toggle("is-stopped", stopped);
      pause.textContent = stopped ? "Play" : "Pause";
      pause.setAttribute("aria-pressed", stopped ? "true" : "false");
      run();
    });
  } else {
    pause.hidden = true;
  }

  if ("IntersectionObserver" in window) {
    new IntersectionObserver(function (seen) { inView = seen[seen.length - 1].isIntersecting; if (inView) load(at + 1); run(); }, { threshold: 0.35 }).observe(frame);
  } else { inView = true; run(); }

  // the stage leans back until it has come up the page
  if (!calm) {
    var due = false;
    var lean = function () {
      due = false;
      var box = frame.parentNode.getBoundingClientRect(), high = window.innerHeight;
      var far = Math.max(0, Math.min(1, (box.top - high * 0.28) / (high * 0.62)));
      frame.style.transform = far ? "rotateX(" + (far * 16).toFixed(2) + "deg) scale(" + (1 - far * 0.07).toFixed(4) + ")" : "none";
    };
    window.addEventListener("scroll", function () { if (!due) { due = true; window.requestAnimationFrame(lean); } }, { passive: true });
    window.addEventListener("resize", lean);
    lean();
  }
})();
