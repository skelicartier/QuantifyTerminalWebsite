#!/usr/bin/env python3
"""Write every price on /pricing from tools/pricing.json.

The prices live in one file so the page, its search snippet, its structured data and the
Monthly/Yearly and INR/USD switches can never disagree. Run from the site root:

    python3 tools/build-pricing.py           # rewrite the generated parts of pricing.html
    python3 tools/build-pricing.py --check   # exit 1 if pricing.html is out of date

What it owns in pricing.html, each between <!-- pricing:NAME --> and <!-- /pricing:NAME -->:

- head:   meta description, Open Graph and Twitter descriptions, Product/Offer JSON-LD;
- plans:  the two plan cards, rendered as Monthly in the default currency, so the page
          reads correctly with scripts off and to a crawler;
- addons: the add-ons strip;
- data:   the figures the page's own script switches between.

Every <a data-signup="KEY"> on the page also gets its default sign-up URL here; the
page script rewrites it when the visitor changes interval or currency.

Everything else on the page (Enterprise, the Founding Member line, the FAQ) is
hand-written HTML: it carries no price.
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


def billing(cat, plan, interval):
    if interval == "month":
        tail = "billed monthly. Cancel anytime."
    else:
        tail = f"billed yearly, upfront. {cat['yearly_label']}."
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
                    "availability": "https://schema.org/InStock",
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
    return f"""        <article class="{cls}" id="{key}" data-plan="{key}" aria-labelledby="plan-{key}">
          <div class="pr-plan-top">
            <h3 class="pr-plan-name" id="plan-{key}">{html.escape(plan["name"])}</h3>{badge}
          </div>
          <p class="pr-plan-line">{html.escape(plan["tagline"])}</p>
          <p class="pr-price"><span class="pr-amount" data-amount>{money(cat, cur, price)}</span> <span class="pr-per" data-per>{html.escape(per_label(cat, cur, "month"))}</span></p>
          <p class="pr-billing" data-billing>{html.escape(billing(cat, plan, "month"))}</p>
          <a class="{btn}" data-signup="{key}" href="{html.escape(signup(cat, key))}">{html.escape(plan["cta"])}</a>
          <ul class="pr-features" aria-label="{html.escape(plan["name"])} includes">
{items}
          </ul>
        </article>"""


def block_plans(cat):
    cards = "\n".join(card(cat, p) for p in cat["plans"])
    return "\n".join("  " + line if line else line for line in cards.splitlines())


def block_addons(cat):
    a = cat["addons"]
    items = "\n".join(f"            <li>{html.escape(i)}</li>" for i in a["items"])
    return f"""        <div class="pr-addons" aria-labelledby="addons-h">
          <h3 class="pr-addons-h" id="addons-h">Add-ons</h3>
          <ul class="pr-addons-list">
{items}
          </ul>
          <p class="pr-addons-note">{html.escape(a["note"])}</p>
        </div>"""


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
    }
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f'  <script type="application/json" id="qt-pricing">{body}</script>'


BLOCKS = {"head": block_head, "plans": block_plans, "addons": block_addons, "data": block_data}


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
        if "{runs}" not in "".join(p["features"]):
            sys.exit(f"{DATA}: {p['key']} has no Deep Research line to put its runs in")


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
