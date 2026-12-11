#!/usr/bin/env python3
"""Write every price on /pricing from tools/pricing.json.

The prices live in one file so the page, its search snippet, its structured data and the
Monthly/Yearly and INR/USD switches can never disagree. Run from the site root:

    python3 tools/build-pricing.py           # rewrite the generated parts of pricing.html
    python3 tools/build-pricing.py --check   # exit 1 if pricing.html is out of date

What it owns in pricing.html, each between <!-- pricing:NAME --> and <!-- /pricing:NAME -->:

- head:       meta description, Open Graph and Twitter descriptions, Product/Offer JSON-LD;
- faq-ld:     the FAQ's structured data;
- topbar:     the line above the header;
- plans:      the two plan cards, rendered as Monthly in the default currency, so the page
              reads correctly with scripts off and to a crawler;
- addons:     the add-ons strip;
- enterprise: the Enterprise box;
- founding:   the Founding Member band, empty while purchases are closed;
- faq:        the FAQ list;
- data:       the figures the page's own script switches between.

Every <a data-signup="KEY"> on the page also gets its default sign-up URL here; the
page script rewrites it when the visitor changes interval or currency.

While `purchases_open` is false (payments switched off), every button says what happens
now (create an account), every billing line says purchases open soon, and the offers are
PreOrder, never InStock: nothing on the page may lead a visitor to think they can pay today.

The backend catalogue the console sells from is compared with this file by
tools/check-catalogue.py.
"""
import html
import json
import os
import re
import sys
from urllib.parse import urlencode

PAGE = "pricing.html"
DATA = os.path.join("tools", "pricing.json")
SITE = "https://www.quantifyterminal.com"
OG_IMAGE = SITE + "/Public/qt_images/optimized/image_30.jpg?v=2"


def load_catalogue():
    """The catalogue the page is written from.

    Today this is tools/pricing.json. When the console publishes
    GET https://<account api>/api/v1/public/pricing, this is the one function to change:
    fetch it here, map it to the same shape, and keep writing static HTML. See the
    `_console_api` note in the data file.
    """
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def group_inr(n):
    """14000 -> 14,000; 140000 -> 1,40,000 (Indian grouping, as the page and en-IN use)."""
    s = str(int(n))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def money(cat, currency, n):
    sym = cat["currencies"][currency]["symbol"]
    return sym + (group_inr(n) if currency == "INR" else f"{int(n):,}")


def amounts(cat, plan):
    """{currency: {month: n, year: n}}; yearly is a rule, not a second set of prices."""
    k = cat["yearly_months_charged"]
    return {cur: {"month": p, "year": p * k} for cur, p in plan["price"].items()}


def per_label(cat, currency, interval):
    tax = cat["currencies"][currency]["tax_note"]
    return f"/ {interval}" + (f" {tax}" if tax else "")


def is_open(cat):
    return bool(cat.get("purchases_open"))


def cta(cat, plan):
    return plan["cta"] if is_open(cat) else cat["cta_closed"]


def billing(cat, plan, interval):
    if interval == "month":
        tail = "one payment for one month. Does not renew automatically."
    else:
        tail = f"one payment for one year, upfront. {cat['yearly_label']}. Does not renew automatically."
    if not is_open(cat):
        # Say what happens now; the billing words follow, so the price still reads right.
        return f"{cat['closed_note']} Then {tail}"
    if plan.get("trial_days"):
        return f"{plan['trial_days']}-day free trial, then {tail}"
    return tail[0].upper() + tail[1:]


def signup(cat, key, interval="month", currency=None):
    q = urlencode({"plan": key, "interval": interval, "currency": currency or cat["currency_default"]})
    return f"{cat['signup_url']}?{q}"


def features(plan):
    runs = plan["deep_research_runs"]["value"]
    return [f.replace("{runs}", str(runs)) for f in plan["features"]]


# --- blocks ---------------------------------------------------------------------------

def block_head(cat):
    t, p = cat["plans"][0], cat["plans"][1]

    def both(plan):
        return f"{money(cat, 'INR', plan['price']['INR'])} a month + GST ({money(cat, 'USD', plan['price']['USD'])})"

    trial = f", with a {p['trial_days']}-day free trial" if p.get("trial_days") else ""
    desc = (f"{t['name']} {both(t)}. {p['name']} {both(p)}{trial}. "
            f"Yearly plans: {cat['yearly_label']}. Enterprise pricing for teams of five or more.")
    d = html.escape(desc, quote=True)

    graph = []
    for plan in cat["plans"]:
        offers = []
        for cur, by in amounts(cat, plan).items():
            for interval, price in by.items():
                spec = {
                    "@type": "UnitPriceSpecification",
                    "price": price,
                    "priceCurrency": cur,
                    "billingDuration": "P1M" if interval == "month" else "P1Y",
                    "unitText": interval.upper(),
                }
                if cat["currencies"][cur]["gst_rate"]:
                    spec["valueAddedTaxIncluded"] = False
                offers.append({
                    "@type": "Offer",
                    "name": f"{plan['name']}, {'monthly' if interval == 'month' else 'yearly'}, {cur}",
                    "price": price,
                    "priceCurrency": cur,
                    # Nothing can be bought while payments are off: PreOrder, never InStock.
                    "availability": "https://schema.org/" + ("InStock" if is_open(cat) else "PreOrder"),
                    "url": f"{SITE}/pricing#{plan['key']}",
                    "priceSpecification": spec,
                })
        graph.append({
            "@type": "Product",
            "@id": f"{SITE}/pricing#{plan['key']}",
            "name": f"Quantify {plan['name']}",
            "description": plan["tagline"],
            "image": OG_IMAGE,
            "brand": {"@type": "Brand", "name": "Quantify Terminal"},
            "category": "Financial research software",
            "url": f"{SITE}/pricing#{plan['key']}",
            "offers": offers,
        })
    ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, indent=2, ensure_ascii=False)
    ld = "\n".join("  " + line for line in ld.splitlines())
    return "\n".join([
        f'  <meta name="description" content="{d}">',
        f'  <meta property="og:description" content="{d}">',
        f'  <meta name="twitter:description" content="{d}">',
        '  <script type="application/ld+json">',
        ld,
        '  </script>',
    ])


def card(cat, plan):
    cur = cat["currency_default"]
    key = plan["key"]
    price = amounts(cat, plan)[cur]["month"]
    cls = "pr-plan pr-plan-featured" if plan.get("featured") else "pr-plan"
    btn = "btn primary pr-cta" if plan.get("featured") else "btn pr-cta"
    badge = f'\n            <span class="pr-badge">{html.escape(plan["badge"])}</span>' if plan.get("badge") else ""
    items = "\n".join(f"            <li>{html.escape(f)}</li>" for f in features(plan))
    tabs = "\n".join(f"            <li>{html.escape(tab)}</li>" for tab in plan["tabs"])
    tabs_heading = (
        f"{len(plan['tabs'])} included tabs" if plan["key"] == "terminal"
        else f"Everything in Terminal, plus {len(plan['tabs'])} Pro tabs"
    )
    dev = (f'\n          <p class="pr-dev">{html.escape(plan["in_development"])}</p>'
           if plan.get("in_development") else "")
    return f"""        <article class="{cls}" id="{key}" data-plan="{key}" aria-labelledby="plan-{key}">
          <div class="pr-plan-top">
            <h3 class="pr-plan-name" id="plan-{key}">{html.escape(plan["name"])}</h3>{badge}
          </div>
          <p class="pr-plan-line">{html.escape(plan["tagline"])}</p>
          <p class="pr-price"><span class="pr-amount" data-amount>{money(cat, cur, price)}</span> <span class="pr-per" data-per>{html.escape(per_label(cat, cur, "month"))}</span></p>
          <p class="pr-billing" data-billing>{html.escape(billing(cat, plan, "month"))}</p>
          <a class="{btn}" data-signup="{key}" href="{html.escape(signup(cat, key))}">{html.escape(cta(cat, plan))}</a>
          <ul class="pr-features" aria-label="{html.escape(plan["name"])} includes">
{items}
          </ul>
          <p class="pr-tabs-head">{html.escape(tabs_heading)}</p>
          <ul class="pr-tabs" aria-label="{html.escape(tabs_heading)}">
{tabs}
          </ul>{dev}
        </article>"""


def block_plans(cat):
    cards = "\n".join(card(cat, p) for p in cat["plans"])
    return "\n".join("  " + line if line else line for line in cards.splitlines())


def block_addons(cat):
    a = cat["addons"]
    currency = cat["currency_default"]
    rows = []
    for item in a["items"]:
        key = item["key"]
        addon = a["catalogue"][key]
        price = addon.get("price")
        if price:
            amount = money(cat, currency, price[currency])
            status = f'<span class="pr-addon-price" data-addon-price>{amount} / month</span>'
            data = f' data-addon="{html.escape(key)}"'
        else:
            status = '<span class="pr-addon-price">Available separately</span>'
            data = ""
        rows.append(
            f'            <li{data}><strong>{html.escape(item["shown_as"])}</strong>{status}</li>'
        )
    items = "\n".join(rows)
    return f"""        <div class="pr-addons" aria-labelledby="addons-h">
          <h3 class="pr-addons-h" id="addons-h">Add-ons</h3>
          <ul class="pr-addons-list">
{items}
          </ul>
          <p class="pr-addons-note">{html.escape(a["note"])}</p>
        </div>"""


def block_topbar(cat):
    pro = cat["plans"][1]
    line = f"{pro['name']}: {pro['tagline'][0].lower()}{pro['tagline'][1:].rstrip('.')}."
    if is_open(cat):
        link = f"Get {pro['name']}."
    else:
        line += f" {cat['closed_note']}"
        link = f"{cat['cta_closed']}."
    href = html.escape(signup(cat, pro["key"]))
    return (f'      <p class="topbar-in">{html.escape(line)} &ndash;\n'
            f'        <a class="topbar-link" data-signup="{pro["key"]}" href="{href}">{html.escape(link)}</a></p>')


def block_enterprise(cat):
    e = cat["enterprise"]
    price, _, pilot = e["note"].partition(". ")
    mail = html.escape(e["contact_email"])
    items = "\n".join(f"            <li>{html.escape(f, quote=False)}</li>" for f in e["features"])
    return f"""        <div class="pr-ent">
          <div class="pr-ent-main">
            <h3 class="pr-ent-h">{html.escape(e["tagline"], quote=False)}</h3>
            <p class="pr-ent-price">{html.escape(price, quote=False)}.</p>
            <p class="pr-ent-pilot">{html.escape(pilot, quote=False)}</p>
            <div class="pr-ent-act">
              <a class="btn pr-ent-btn" href="mailto:{mail}">{html.escape(e["cta"])}</a>
              <a class="pr-ent-mail" href="mailto:{mail}">{mail}</a>
            </div>
          </div>
          <ul class="pr-ent-list" aria-label="{html.escape(e["name"])} includes">
{items}
          </ul>
        </div>"""


def block_founding(cat):
    if not is_open(cat):
        return "    <!-- The Founding Member offer shows only once purchases are open (purchases_open in tools/pricing.json). -->"
    head, _, rest = cat["founding_member"].partition(": ")
    rest = html.escape(rest.rstrip(".")).replace("waitlist", '<a href="/early-access">waitlist</a>', 1)
    return f"""    <section class="section tight pr-founding-band" aria-label="Founding Member offer">
      <div class="container">
        <p class="pr-founding"><strong>{html.escape(head)}:</strong> {rest}<span class="mark-dot">.</span></p>
      </div>
    </section>"""


def block_faq(cat):
    return "\n".join(
        f"          <li><strong>{html.escape(f['q'], quote=False)}</strong><span>{html.escape(f['a'], quote=False)}</span></li>"
        for f in cat["faq"]
    )


def block_faq_ld(cat):
    entities = [
        {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
        for f in cat["faq"]
    ]
    ld = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": entities},
                    indent=2, ensure_ascii=False)
    ld = "\n".join("  " + line for line in ld.splitlines())
    return "  <script type=\"application/ld+json\">\n" + ld + "\n  </script>"


def block_data(cat):
    data = {
        "signup": cat["signup_url"],
        "currencies": list(cat["currencies"]),
        "default": cat["currency_default"],
        "symbols": {c: v["symbol"] for c, v in cat["currencies"].items()},
        "per": {c: {i: per_label(cat, c, i) for i in ("month", "year")} for c in cat["currencies"]},
        "plans": {
            p["key"]: {
                "amounts": amounts(cat, p),
                "billing": {i: billing(cat, p, i) for i in ("month", "year")},
            }
            for p in cat["plans"]
        },
        "addons": {
            key: {"amounts": amounts(cat, {"price": addon["price"]})}
            for key, addon in cat["addons"]["catalogue"].items()
            if addon.get("offered") and addon.get("price")
        },
    }
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f'  <script type="application/json" id="qt-pricing">{body}</script>'


BLOCKS = {
    "head": block_head,
    "faq-ld": block_faq_ld,
    "topbar": block_topbar,
    "plans": block_plans,
    "addons": block_addons,
    "enterprise": block_enterprise,
    "founding": block_founding,
    "faq": block_faq,
    "data": block_data,
}


def render(text, cat):
    for name, fn in BLOCKS.items():
        pat = re.compile(rf"(<!-- pricing:{name} [^>]*-->)\n.*?\n?([ \t]*<!-- /pricing:{name} -->)", re.S)
        if not pat.search(text):
            sys.exit(f"{PAGE}: no <!-- pricing:{name} --> block")
        text = pat.sub(lambda m: m.group(1) + "\n" + fn(cat) + "\n" + m.group(2), text, count=1)

    keys = {p["key"] for p in cat["plans"]}

    def fix(m):
        key = m.group(2)
        if key not in keys:
            sys.exit(f"{PAGE}: data-signup=\"{key}\" is not a plan in {DATA}")
        return f'{m.group(1)}href="{html.escape(signup(cat, key))}"'

    return re.sub(r'(<a [^>]*data-signup="([^"]+)" )href="[^"]*"', fix, text)


def check_data(cat):
    for p in cat["plans"]:
        for cur in cat["currencies"]:
            if not isinstance(p["price"].get(cur), int):
                sys.exit(f"{DATA}: {p['key']} has no whole-number {cur} price")
        if p["deep_research_runs"]["value"] and "{runs}" not in "".join(p["features"]):
            sys.exit(f"{DATA}: {p['key']} has no Deep Research line to put its runs in")
        if not p.get("tabs"):
            sys.exit(f"{DATA}: {p['key']} has no tab list")
    known = cat["addons"]["catalogue"]
    for item in cat["addons"]["items"]:
        key = item.get("key")
        if key is not None and not known.get(key, {}).get("offered") and not item.get("show_when_unavailable"):
            sys.exit(f"{DATA}: the page shows add-on {key!r}, which the catalogue does not offer")
    if not is_open(cat) and not (cat.get("cta_closed") and cat.get("closed_note")):
        sys.exit(f"{DATA}: purchases are closed, so cta_closed and closed_note are needed")


def main():
    check_only = "--check" in sys.argv[1:]
    cat = load_catalogue()
    check_data(cat)
    text = open(PAGE, encoding="utf-8").read()
    new = render(text, cat)
    unconfirmed = [f"{p['name']} {p['deep_research_runs']['value']}" for p in cat["plans"]
                   if not p["deep_research_runs"].get("confirmed")]
    if unconfirmed:
        print("note: Deep Research runs not yet confirmed by the founder: " + ", ".join(unconfirmed))
    if check_only:
        if new != text:
            print(f"{PAGE} is out of date with {DATA}: run python3 tools/build-pricing.py")
            sys.exit(1)
        print(f"{PAGE} matches {DATA}")
        return
    if new != text:
        open(PAGE, "w", encoding="utf-8").write(new)
        print(f"{PAGE} written from {DATA}")
    else:
        print(f"{PAGE} already matches {DATA}")


if __name__ == "__main__":
    main()
