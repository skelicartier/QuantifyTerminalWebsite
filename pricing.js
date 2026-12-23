/* The Monthly/Yearly switch on the pricing pages.
 *
 * Each region has its own page in its own currency: /pricing in US dollars, /in/pricing in
 * Indian rupees plus GST. The currency is the page's, never guessed here; changing it is a
 * link to the other page (the region chooser), which works with this script off.
 *
 * Every figure comes from the JSON that tools/build-pricing.py writes into the page
 * (#qt-pricing) from tools/pricing.json; nothing here holds a price, and nothing is
 * fetched. The page is already correct with this script off: it shows Monthly.
 *
 * ?interval=year opens the page on Yearly. The region links carry the period chosen, so
 * moving between regions keeps it. Nothing is stored: no cookie, no local storage.
 */
(function () {
  "use strict";
  var node = document.getElementById("qt-pricing");
  if (!node) return;
  var data;
  try { data = JSON.parse(node.textContent); } catch (e) { return; }

  var interval = "month";
  try {
    if (new URLSearchParams(window.location.search).get("interval") === "year") interval = "year";
  } catch (e) { interval = "month"; }

  function signupUrl(plan) {
    return data.signup + "?plan=" + encodeURIComponent(plan) +
      "&interval=" + interval + "&currency=" + encodeURIComponent(data.currency);
  }

  function withInterval(href) {
    if (interval !== "year") return href;
    return href + (href.indexOf("?") === -1 ? "?" : "&") + "interval=year";
  }

  function render() {
    Object.keys(data.plans).forEach(function (key) {
      var plan = data.plans[key];
      var card = document.querySelector('[data-plan="' + key + '"]');
      if (!card) return;
      var amount = card.querySelector("[data-amount]");
      var per = card.querySelector("[data-per]");
      var billing = card.querySelector("[data-billing]");
      if (amount) amount.textContent = plan.price[interval];
      if (per) per.textContent = data.per[interval];
      if (billing) billing.textContent = plan.billing[interval];
    });
    document.querySelectorAll("a[data-signup]").forEach(function (a) {
      a.setAttribute("href", signupUrl(a.getAttribute("data-signup")));
    });
    document.querySelectorAll("[data-interval]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-interval") === interval));
    });
    document.querySelectorAll("a[data-region]").forEach(function (a) {
      a.setAttribute("href", withInterval(a.getAttribute("data-region")));
    });
  }

  document.addEventListener("click", function (e) {
    var b = e.target.closest ? e.target.closest("[data-interval]") : null;
    if (!b) return;
    interval = b.getAttribute("data-interval") === "year" ? "year" : "month";
    render();
  });

  var seg = document.querySelector("[data-pr-interval]");
  if (seg) seg.hidden = false;
  render();
})();
