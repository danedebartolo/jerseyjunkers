/* Jersey Junkers® guides: progressive enhancement only. All content is in the HTML without this file. */
(function () {
  if (document.querySelector(".jjg-sticky-cta")) document.body.classList.add("jjg-has-sticky");
  var toc = document.querySelector(".jjg-toc");
  if (toc && window.matchMedia("(max-width:999px)").matches) toc.open = false;

  // Hub search + category filter
  var input = document.getElementById("guide-search");
  var chips = document.querySelectorAll(".jjg-chip[data-filter]");
  var items = document.querySelectorAll(".jjg-hub-sections .jjg-hub-item");
  var count = document.querySelector(".jjg-results-count");
  var featured = document.querySelector(".jjg-hub-featured");
  var active = "all";
  function apply() {
    var q = (input && input.value || "").trim().toLowerCase();
    var shown = 0;
    items.forEach(function (li) {
      var ok = (active === "all" || li.dataset.category === active) && (!q || li.dataset.title.indexOf(q) !== -1);
      li.hidden = !ok; if (ok) shown++;
    });
    document.querySelectorAll(".jjg-hub-section").forEach(function (s) {
      s.hidden = !s.querySelector(".jjg-hub-item:not([hidden])");
    });
    var filtering = q || active !== "all";
    if (featured) featured.hidden = !!filtering;
    if (count) count.textContent = filtering ? shown + (shown === 1 ? " guide" : " guides") + " found" : "";
  }
  if (input) {
    input.addEventListener("input", apply);
    var p = new URLSearchParams(location.search).get("q");
    if (p) input.value = p;
  }
  chips.forEach(function (c) {
    c.addEventListener("click", function () {
      active = c.dataset.filter;
      chips.forEach(function (o) { o.setAttribute("aria-pressed", String(o === c)); });
      apply();
    });
  });
  if (items.length) apply();

  // Analytics: uses the site's existing gtag (GA4 G-HERW72JPRR). Adds no new tags.
  // Phone links keep the site's own gtag_report_conversion onclick for the Ads call conversion.
  var main = document.querySelector("main[data-guide]");
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("[data-jj-event]");
    if (!a || typeof window.gtag !== "function") return;
    window.gtag("event", "guide_" + a.dataset.jjEvent, {
      guide_slug: main ? main.dataset.guide : "hub",
      guide_category: main ? main.dataset.guideCategory : "hub",
      link_url: a.getAttribute("href")
    });
  });
})();
