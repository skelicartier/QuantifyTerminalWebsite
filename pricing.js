/* The Monthly/Yearly and INR/USD switches on /pricing.
 *
 * Every figure comes from the JSON that tools/build-pricing.py writes into the page
 * (#qt-pricing) from tools/pricing.json; nothing here holds a price, and nothing is
 * fetched. The page is already correct with this script off: it shows Monthly in INR.
 *
 * Currency: ?currency= wins when it names a currency on sale; otherwise a visitor whose
 * clock is not on Indian time sees US dollars (buyers outside India pay in dollars, with no
 * GST), and everyone else the catalogue's default (INR). Either can be switched by hand.
 * data.currencies lists only the currencies on sale, so a currency that is not sold is never
 * selected, never put in a sign-up link, and the currency switch stays hidden while only one
 * is on sale.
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

  // Indian time zones: anyone else is most likely buying from outside India.
  var INDIA_ZONES = ["Asia/Kolkata", "Asia/Calcutta"];

  function localCurrency() {
    var zone = "";
    try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { zone = ""; }
    if (zone && INDIA_ZONES.indexOf(zone) === -1 && data.currencies.indexOf("USD") !== -1) return "USD";
    return data.default;
  }

  function guessCurrency() {
    var asked = param("currency").toUpperCase();
    if (data.currencies.indexOf(asked) !== -1) return asked;
    return localCurrency();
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
    // Add-ons are priced by the month only: the currency moves them, the interval does not.
    // A tab sold as an add-on shows its price twice: in the add-ons list and in the Compare table.
    Object.keys(data.addons || {}).forEach(function (key) {
      document.querySelectorAll('[data-addon="' + key + '"]').forEach(function (row) {
        var amount = row.querySelector("[data-amount]");
        var per = row.querySelector("[data-per]");
        if (amount) amount.textContent = format(state.currency, data.addons[key][state.currency]);
        if (per) per.textContent = data.per[state.currency].month;
      });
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
  var currencySwitch = document.querySelector("[data-pr-currency]");
  if (currencySwitch) currencySwitch.hidden = data.currencies.length < 2;
  render();
})();
