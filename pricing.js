/* The Monthly/Yearly and INR/USD switches on /pricing.
 *
 * Every figure comes from the JSON that tools/build-pricing.py writes into the page
 * (#qt-pricing) from tools/pricing.json; nothing here holds a price, and nothing is
 * fetched. The page is already correct with this script off: it shows Monthly in INR.
 *
 * Currency: ?currency=INR|USD wins; otherwise INR for a visitor whose time zone or
 * browser language says India, USD for one whose time zone says elsewhere, and INR when
 * the browser tells us nothing.
 */
(function () {
  "use strict";
  var node = document.getElementById("qt-pricing");
  if (!node) return;
  var data;
  try { data = JSON.parse(node.textContent); } catch (e) { return; }

  var params;
  try { params = new URLSearchParams(window.location.search); } catch (e) { params = null; }

  function param(name) {
    return params ? (params.get(name) || "").trim() : "";
  }

  function guessCurrency() {
    var asked = param("currency").toUpperCase();
    if (data.currencies.indexOf(asked) !== -1) return asked;
    try {
      var tz = (Intl.DateTimeFormat().resolvedOptions().timeZone || "");
      if (/^Asia\/(Kolkata|Calcutta)$/.test(tz)) return "INR";
      var langs = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || ""];
      for (var i = 0; i < langs.length; i++) {
        if (/-IN$/i.test(langs[i] || "")) return "INR";
      }
      if (tz && tz !== "UTC" && tz !== "Etc/UTC") return "USD";
    } catch (e) { /* the browser cannot tell; fall through */ }
    return data.default;
  }

  var state = {
    interval: param("interval") === "year" ? "year" : "month",
    currency: guessCurrency()
  };

  function format(currency, n) {
    var locale = currency === "INR" ? "en-IN" : "en-US";
    var num;
    try { num = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(n); }
    catch (e) { num = String(n); }
    return data.symbols[currency] + num;
  }

  function signupUrl(plan) {
    return data.signup + "?plan=" + encodeURIComponent(plan) +
      "&interval=" + state.interval + "&currency=" + state.currency;
  }

  function render() {
    Object.keys(data.plans).forEach(function (key) {
      var plan = data.plans[key];
      var card = document.querySelector('[data-plan="' + key + '"]');
      if (!card) return;
      var amount = card.querySelector("[data-amount]");
      var per = card.querySelector("[data-per]");
      var billing = card.querySelector("[data-billing]");
      if (amount) amount.textContent = format(state.currency, plan.amounts[state.currency][state.interval]);
      if (per) per.textContent = data.per[state.currency][state.interval];
      if (billing) billing.textContent = plan.billing[state.interval];
    });
    document.querySelectorAll("a[data-signup]").forEach(function (a) {
      a.setAttribute("href", signupUrl(a.getAttribute("data-signup")));
    });
    document.querySelectorAll("[data-interval]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-interval") === state.interval));
    });
    document.querySelectorAll("[data-currency]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-currency") === state.currency));
    });
  }

  document.addEventListener("click", function (e) {
    var b = e.target.closest ? e.target.closest("[data-interval], [data-currency]") : null;
    if (!b) return;
    if (b.hasAttribute("data-interval")) state.interval = b.getAttribute("data-interval");
    else state.currency = b.getAttribute("data-currency");
    render();
  });

  var switches = document.querySelector("[data-pr-switches]");
  if (switches) switches.hidden = false;
  render();
})();
