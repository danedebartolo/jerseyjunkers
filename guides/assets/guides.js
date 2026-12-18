/* Jersey Junkers® guides: progressive enhancement only. All content is in the HTML without this file. */
(function () {
  if (document.querySelector(".jjg-sticky-cta")) document.body.classList.add("jjg-has-sticky");
  var toc = document.querySelector(".jjg-toc");
  if (toc && window.matchMedia("(max-width:999px)").matches) toc.open = false;

  // Hub search
  var input = document.getElementById("guide-search");
  var items = document.querySelectorAll(".jjg-hub-sections .jjg-hub-item");
  var count = document.querySelector(".jjg-results-count");
  var hideWhenSearching = document.querySelectorAll(".jjg-jump, .jjg-back-top, .jjg-pick-block");
  var request = document.getElementById("request-guide");
  function apply() {
    var q = (input && input.value || "").trim().toLowerCase();
    var shown = 0;
    items.forEach(function (li) {
      var ok = !q || li.dataset.title.indexOf(q) !== -1;
      li.hidden = !ok; if (ok) shown++;
    });
    var results = document.querySelector(".jjg-search-results");
    if (results) results.hidden = !q;
    document.querySelectorAll(".jjg-hub-group, .jjg-hub-section").forEach(function (s) {
      s.hidden = !s.querySelector(".jjg-hub-item:not([hidden])");
    });
    hideWhenSearching.forEach(function (el) { el.hidden = !!q; });
    if (count) count.textContent = q ? shown + (shown === 1 ? " guide" : " guides") + " found" : "";
    var none = document.querySelector(".jjg-no-results");
    if (none) none.hidden = !(q && shown === 0);
    var topic = document.getElementById("rq-topic");
    if (topic && q && shown === 0 && !topic.dataset.touched) topic.value = input.value.trim();
  }
  if (input) {
    input.addEventListener("input", apply);
    var p = new URLSearchParams(location.search).get("q");
    if (p) input.value = p;
  }
  if (items.length) apply();
  function openRequest() { if (request) { request.open = true; } }
  if (location.hash === "#request-guide" || new URLSearchParams(location.search).get("request")) openRequest();
  window.addEventListener("hashchange", function () { if (location.hash === "#request-guide") openRequest(); });
  document.querySelectorAll("[data-open-request]").forEach(function (a) { a.addEventListener("click", openRequest); });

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

  // Request a guide: posts JSON to /api/guide-request. Works only with JS; the form is optional.
  document.querySelectorAll(".jjg-request-form").forEach(function (f) {
    var notify = f.querySelector("#rq-notify"), box = f.querySelector(".jjg-request-email");
    var email = f.querySelector("#rq-email"), topic = f.querySelector("#rq-topic");
    var status = f.querySelector(".jjg-request-status"), btn = f.querySelector("button[type=submit]");
    box.hidden = !notify.checked;
    var sent = new URLSearchParams(location.search).get("request");
    if (sent === "sent") { status.textContent = "Thanks! We've got your request."; status.className = "jjg-request-status is-ok"; }
    if (sent === "error") { status.textContent = "Sorry, that didn't go through. Please check the form and try again."; status.className = "jjg-request-status is-error"; }
    topic.addEventListener("input", function () { topic.dataset.touched = "1"; });
    notify.addEventListener("change", function () { box.hidden = !notify.checked; if (notify.checked) email.focus(); });
    function say(msg, ok) { status.textContent = msg; status.className = "jjg-request-status " + (ok ? "is-ok" : "is-error"); }
    f.addEventListener("submit", function (e) {
      e.preventDefault();
      var t = topic.value.trim();
      if (t.length < 3) { say("Please describe the topic in a few words.", false); topic.focus(); return; }
      var em = notify.checked ? email.value.trim() : "";
      if (notify.checked && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(em)) { say("Please enter a valid email, or uncheck the email box.", false); email.focus(); return; }
      btn.disabled = true; say("Sending…", true);
      fetch("/api/guide-request", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic: t, details: f.querySelector("#rq-details").value.trim(), notify: notify.checked, email: em,
          website: f.querySelector("#rq-website").value, page: f.dataset.page })
      }).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        f.reset(); box.hidden = true; delete topic.dataset.touched;
        say(em ? "Thanks! We'll email you if we publish this guide." : "Thanks! We've got your request.", true);
        if (typeof window.gtag === "function") window.gtag("event", "guide_request_submit", { guide_slug: f.dataset.page, notify: !!em });
      }).catch(function () {
        say("Sorry, that didn't go through. Please try again, or call 888-533-5865.", false);
      }).then(function () { btn.disabled = false; });
    });
  });
})();

document.querySelectorAll(".jjg-chip").forEach(function(c){c.addEventListener("click",function(){var i=document.getElementById("guide-search");if(!i)return;i.value=c.getAttribute("data-q");i.dispatchEvent(new Event("input",{bubbles:true}));var r=document.querySelector(".jjg-search-results");if(r)r.scrollIntoView({behavior:"smooth",block:"start"});});});

document.querySelectorAll(".jjg-focus-search").forEach(function(a){a.addEventListener("click",function(e){var i=document.getElementById("guide-search");if(!i)return;e.preventDefault();i.scrollIntoView({behavior:"smooth",block:"center"});setTimeout(function(){i.focus();},350);});});
