#!/usr/bin/env python3
"""Write every price on the pricing pages from tools/pricing.json.

There is one pricing page per region (`regions` in the data file), each in its own currency
only: /pricing in US dollars for everyone outside India, and /in/pricing in Indian rupees plus
GST for India. pricing.html is the page edited by hand; in/pricing.html is written whole from
it, so there are never two copies to keep in step. The prices live in one file so the pages,
their search snippets, their structured data and the Monthly/Yearly switch can never disagree.
Run from the site root:

    python3 tools/build-pricing.py           # rewrite pricing.html's generated parts, write in/pricing.html
    python3 tools/build-pricing.py --check   # exit 1 if either page is out of date

What it owns in pricing.html, each between <!-- pricing:NAME --> and <!-- /pricing:NAME -->,
written once per region:

- head:       title, meta description, canonical, hreflang alternates (every region, and
              x-default), Open Graph and Twitter title, description and URL, Product/Offer
              JSON-LD with offers in the region's currency only, and the breadcrumb;
- faq-ld:     the FAQ's structured data;
- topbar:     the line above the header;
- regions:    the region chooser beside the Monthly/Yearly switch: a link to each region's
              page, the current one marked. The global link carries ?region=global, which
              stops vercel.json sending a visitor in India back to /in/pricing;
- plans:      the two plan cards, rendered as Monthly in the region's currency, so the page
              reads correctly with scripts off and to a crawler. A card says what the plan
              gives you, a line each ("Label: what it is"), never a bare list of tab names;
- compare:    the Compare plans table: every tab once, in headed groups, with one line on
              what it does and a tick under each plan that opens it; the allowances; and
              the tabs sold as add-ons, each with its monthly price;
- addons:     the add-ons list: each priced add-on with what it is and its monthly price,
              then the ones named without a price;
- enterprise: the Enterprise box;
- founding:   the Founding Member band, empty unless purchases are open and founding_member_live;
- faq:        the FAQ list;
- data:       the figures the page's own script switches between (each plan by interval).

Every <a data-signup="KEY"> on the page also gets its default sign-up URL here, in the
region's currency; the page script rewrites it when the visitor changes interval.

The other region's page is the same page with its own blocks, its own <html lang>, the header
and menu's Pricing link pointing at its own address, and the footer tools/build-footer.py
writes for it.

Each page is read back before it is written or passed (check_page): every price, tax note,
offer and sign-up link in the region's currency only, its own canonical, every region's page
as an hreflang alternate, and its own entry marked in the region chooser. vercel.json must
send a visitor from a region's `country` at /pricing to that region's page unless the address
carries ?region= (check_redirects).

While `purchases_open` is false (payments switched off), every button says what happens
now (create an account), every billing line says purchases open soon, and the offers are
PreOrder, never InStock: nothing on the page may lead a visitor to think they can pay today.

Payment is one-time (a month or a year, paid again to renew), so the line under a price comes
from `billing_lines` and never says "billed monthly", "renews" or "cancel anytime". Add-ons
are not sold at checkout while `addons.purchasable` is false: each shows its price, and the
list says "On request" with the contact address instead of a button.

The backend catalogue the console sells from is compared with this file by
tools/check-catalogue.py.
"""
import html
import importlib.util
import json
import os
import re
import sys
from urllib.parse import urlencode

PAGE = "pricing.html"
DATA = os.path.join("tools", "pricing.json")
SITE = "https://www.quantifyterminal.com"
OG_IMAGE = SITE + "/Public/qt_images/optimized/image_30.jpg?v=2"
FOOTER = re.compile(r'<footer class="site-footer">.*?</footer>', re.S)


def load_catalogue():
    """The catalogue the pages are written from.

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
    """The line under a price: one payment for the period, nothing renewing by itself."""
    line = cat["billing_lines"][interval].replace("{yearly_label}", cat["yearly_label"])
    if not is_open(cat):
        # Say what happens now; the payment words follow, so the price still reads right.
        return f"{cat['closed_note']} {line}"
    if plan.get("trial_days"):
        return f"{plan['trial_days']}-day free trial, then {line[0].lower()}{line[1:]}"
    return line


def purchasable(cat):
    """The currencies a visitor can pay in today, in catalogue order."""
    return [c for c, v in cat["currencies"].items() if v.get("purchasable", True)]


# --- regions --------------------------------------------------------------------------

def default_region(cat):
    """The page for everyone else: /pricing, and the hreflang x-default."""
    return next(r for r in cat["regions"] if r.get("x_default"))


def page_url(region):
    return SITE + region["path"]


def slug(region):
    return region["file"][: -len(".html")]


def answer(faq, region):
    """An FAQ answer: one string for every page, or {region key: string}."""
    a = faq["a"]
    return a[region["key"]] if isinstance(a, dict) else a


def signup(cat, key, region, interval="month"):
    q = urlencode({"plan": key, "interval": interval, "currency": region["currency"]})
    return f"{cat['signup_url']}?{q}"


def allowance(plan, name):
    """A plan's monthly figure by name: deep_research_runs, portfolios or ai_chat_messages."""
    if name == "deep_research_runs":
        return plan["deep_research_runs"]["value"]
    return plan["allowances"][name]


def features(plan):
    """The plan's lines as the page shows them, each figure filled in from the plan's own."""
    fills = {
        "{runs}": allowance(plan, "deep_research_runs"),
        "{portfolios}": allowance(plan, "portfolios"),
        "{ai_chat}": allowance(plan, "ai_chat_messages"),
    }
    lines = []
    for line in plan["features"]:
        for mark, n in fills.items():
            line = line.replace(mark, f"{n:,}")
        lines.append(line)
    return lines


def feature_html(line):
    """'Label: what it is' with the label set apart; a line with no ': ' is all label."""
    label, sep, rest = line.partition(": ")
    if not sep:
        return f"<strong>{html.escape(line)}</strong>"
    return f"<strong>{html.escape(label)}:</strong> {html.escape(rest)}"


def addon_price(cat, item):
    """{currency: monthly price} for a priced add-on, from the catalogue by key."""
    return cat["addons"]["catalogue"][item["key"]]["price"]


def ld_script(data):
    ld = json.dumps(data, indent=2, ensure_ascii=False)
    ld = "\n".join("  " + line for line in ld.splitlines())
    return '  <script type="application/ld+json">\n' + ld + "\n  </script>"


# --- blocks ---------------------------------------------------------------------------

def block_head(cat, region):
    cur = region["currency"]
    tax = cat["currencies"][cur]["tax_note"]
    t, p = cat["plans"][0], cat["plans"][1]

    def a_month(plan):
        return f"{money(cat, cur, plan['price'][cur])} a month" + (f" {tax}" if tax else "")

    trial = f", with a {p['trial_days']}-day free trial" if p.get("trial_days") else ""
    desc = (f"{t['name']} {a_month(t)}. {p['name']} {a_month(p)}{trial}. "
            f"Yearly plans: {cat['yearly_label']}. Enterprise pricing for teams of five or more.")
    d = html.escape(desc, quote=True)
    title = html.escape(region["title"], quote=True)
    url = page_url(region)

    graph = []
    for plan in cat["plans"]:
        offers = []
        for interval, price in amounts(cat, plan)[cur].items():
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
                "availability": "https://schema.org/" + ("InStock" if is_open(cat) and not plan.get("coming_soon") else "PreOrder"),
                "url": f"{url}#{plan['key']}",
                "priceSpecification": spec,
            })
        graph.append({
            "@type": "Product",
            "@id": f"{url}#{plan['key']}",
            "name": f"Quantify {plan['name']}",
            "description": plan["tagline"],
            "image": OG_IMAGE,
            "brand": {"@type": "Brand", "name": "Quantify Terminal"},
            "category": "Financial research software",
            "url": f"{url}#{plan['key']}",
            "offers": offers,
        })
    crumbs = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": region["breadcrumb"], "item": url},
        ],
    }
    alternates = [(r["hreflang"], page_url(r)) for r in cat["regions"]]
    alternates.append(("x-default", page_url(default_region(cat))))
    return "\n".join([
        f"  <title>{title}</title>",
        f'  <meta name="description" content="{d}">',
        f'  <link rel="canonical" href="{url}">',
        *(f'  <link rel="alternate" hreflang="{lang}" href="{href}">' for lang, href in alternates),
        f'  <meta property="og:title" content="{title}">',
        f'  <meta property="og:description" content="{d}">',
        f'  <meta property="og:url" content="{url}">',
        f'  <meta name="twitter:title" content="{title}">',
        f'  <meta name="twitter:description" content="{d}">',
        ld_script({"@context": "https://schema.org", "@graph": graph}),
        ld_script(crumbs),
    ])


def block_regions(cat, region):
    """No region chooser (the founder, 23 Dec 2026): the visitor's country picks the page and
    its currency, through the redirects in vercel.json. The block stays empty."""
    return ""


def card(cat, plan, region):
    cur = region["currency"]
    key = plan["key"]
    price = amounts(cat, plan)[cur]["month"]
    cls = "pr-plan pr-plan-featured" if plan.get("featured") else "pr-plan"
    btn = "btn primary pr-cta"  # both buttons solid black (the founder, 19 Dec 2026)
    badge = f'\n            <span class="pr-badge">{html.escape(plan["badge"])}</span>' if plan.get("badge") else ""
    items = "\n".join(f"            <li>{feature_html(f)}</li>" for f in features(plan))
    dev = (f'\n          <p class="pr-dev">{html.escape(plan["in_development"])}</p>'
           if plan.get("in_development") else "")
    if plan.get("coming_soon"):
        button = f'<span class="{btn} pr-cta-soon" aria-disabled="true">Coming soon</span>'
    else:
        button = f'<a class="{btn}" data-signup="{key}" href="{html.escape(signup(cat, key, region))}">{html.escape(cta(cat, plan))}</a>'
    return f"""        <article class="{cls}" id="{key}" data-plan="{key}" aria-labelledby="plan-{key}">
          <div class="pr-plan-top">
            <h2 class="pr-plan-name" id="plan-{key}">{html.escape(plan["name"])}</h2>{badge}
          </div>
          <p class="pr-plan-line">{html.escape(plan["tagline"])}</p>
          <p class="pr-price"><span class="pr-amount" data-amount>{money(cat, cur, price)}</span> <span class="pr-per" data-per>{html.escape(per_label(cat, cur, "month"))}</span></p>
          <p class="pr-billing" data-billing>{html.escape(billing(cat, plan, "month"))}</p>
          {button}
          <ul class="pr-features" aria-label="{html.escape(plan["name"])} includes">
{items}
          </ul>{dev}
        </article>"""


def block_plans(cat, region):
    cards = "\n".join(card(cat, p, region) for p in cat["plans"])
    return "\n".join("  " + line if line else line for line in cards.splitlines())


TICK = ('<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" focusable="false">'
        '<path d="M3 8.6l3.3 3.2L13 4.6" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>')


def block_compare(cat, region):
    """Every tab in a row, by group: a tick under each plan that opens it, the allowances as
    figures, and the tabs sold as add-ons with their monthly price."""
    c = cat["compare"]
    cur = region["currency"]
    plans = cat["plans"]
    per = html.escape(per_label(cat, cur, "month"))
    yes = f'<span class="pr-cmp-yes">{TICK}</span><span class="pr-sr">{html.escape(c["included"])}</span>'
    no = f'<span class="pr-cmp-no" aria-hidden="true">&ndash;</span><span class="pr-sr">{html.escape(c["not_included"])}</span>'
    addon_desc = {i["key"]: i["desc"] for i in cat["addons"]["items"]}

    def cap(name, desc):
        return (f'<th scope="row"><div class="pr-cmp-cap"><span class="pr-cmp-name">{html.escape(name)}</span> '
                f'<span class="pr-cmp-desc">{html.escape(desc)}</span></div></th>')

    out = []
    for group in c["groups"]:
        heads = "".join(f'\n                <th scope="col" class="pr-cmp-plan">{html.escape(p["name"])}</th>' for p in plans)
        out.append(f"""              <tr class="pr-cmp-group">
                <th scope="col">{html.escape(group["title"])}</th>{heads}
              </tr>""")
        for row in group["rows"]:
            if row.get("addon"):
                key = row["addon"]
                price = money(cat, cur, cat["addons"]["catalogue"][key]["price"][cur])
                # The same price under every plan: the add-on is bought on either, for this much a month.
                cell = (f'<td class="pr-cmp-addon" data-addon="{html.escape(key)}"><span class="pr-cmp-price">'
                        f'<span class="pr-addon-amount" data-amount>{price}</span> '
                        f'<span class="pr-per" data-per>{per}</span></span></td>')
                out.append(f"""              <tr>
                {cap(row["name"], addon_desc[key])}
                {"".join(cell for _ in plans)}
              </tr>""")
                continue
            if row.get("allowance"):
                cells = []
                for p in plans:
                    n = allowance(p, row["allowance"])
                    cells.append(f'<td class="pr-cmp-num">{n:,}</td>' if n else f"<td>{no}</td>")
            else:
                cells = [f"<td>{yes if p['key'] in row['plans'] else no}</td>" for p in plans]
            cells = "".join("\n                " + cell for cell in cells)
            out.append(f"""              <tr>
                {cap(row["name"], row["desc"])}{cells}
              </tr>""")
    rows = "\n".join(out)
    cols = '<col class="pr-cmp-c">' * len(plans)
    note = f'\n            <p class="pr-cmp-note">{html.escape(c["note"])}</p>' if c.get("note") else ""
    return f"""        <div class="pr-cmp" id="compare">
          <div class="pr-cmp-top">
            <h2 class="pr-cmp-h" id="compare-h">{html.escape(c["heading"])}</h2>{note}
          </div>
          <table class="pr-cmp-table" aria-labelledby="compare-h">
            <colgroup><col>{cols}</colgroup>
            <tbody>
{rows}
            </tbody>
          </table>
        </div>"""


def block_addons(cat, region):
    a = cat["addons"]
    cur = region["currency"]
    per = html.escape(per_label(cat, cur, "month"))
    rows = "\n".join(
        f"""            <li class="pr-addon" data-addon="{html.escape(i["key"])}">
              <span class="pr-addon-name">{html.escape(i["shown_as"])}</span>
              <span class="pr-addon-desc">{html.escape(i["desc"])}</span>
              <span class="pr-addon-price"><span class="pr-addon-amount" data-amount>{money(cat, cur, addon_price(cat, i)[cur])}</span> <span class="pr-per" data-per>{per}</span></span>
            </li>"""
        for i in a["items"]
    )
    # No button in either case. While add-ons are not sold at checkout they are arranged with the
    # company: the note says "On request" with the contact address. Once they are, and while
    # payments are off, it says purchases open soon.
    note = html.escape(a["note"])
    if not a.get("purchasable"):
        mail = html.escape(cat["enterprise"]["contact_email"])
        note += f' On request: <a href="mailto:{mail}">{mail}</a>'
    elif not is_open(cat):
        note += " " + html.escape(cat["closed_note"])
    also = "\n".join(f"              <li>{html.escape(i['shown_as'])}</li>" for i in a.get("also", []))
    more = f"""
          <div class="pr-addons-more">
            <p class="pr-addons-h">Also</p>
            <ul class="pr-addons-list">
{also}
            </ul>
          </div>""" if also else ""
    return f"""        <div class="pr-addons" aria-labelledby="addons-h">
          <div class="pr-addons-top">
            <h2 class="pr-addons-h" id="addons-h">Add-ons</h2>
            <p class="pr-addons-note">{note}</p>
          </div>
          <ul class="pr-addon-rows">
{rows}
          </ul>{more}
        </div>"""


def block_topbar(cat, region):
    # The plan the banner sells: the first one on sale (Terminal while Pro is Coming soon).
    on_sale = [p for p in cat["plans"] if not p.get("coming_soon")]
    pro = on_sale[-1] if on_sale else cat["plans"][1]
    tagline = pro["tagline"].rstrip(".")
    # A tagline that opens with a plan's name ("Terminal, plus ...") keeps its capital.
    if not any(tagline.startswith(p["name"]) for p in cat["plans"]):
        tagline = tagline[0].lower() + tagline[1:]
    line = f"{pro['name']}: {tagline}."
    if is_open(cat):
        link = f"{pro['cta']}."
    else:
        line += f" {cat['closed_note']}"
        link = f"{cat['cta_closed']}."
    href = html.escape(signup(cat, pro["key"], region))
    return (f'      <p class="topbar-in">{html.escape(line)} &ndash;\n'
            f'        <a class="topbar-link" data-signup="{pro["key"]}" href="{href}">{html.escape(link)}</a></p>')


def block_enterprise(cat, region):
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


def block_founding(cat, region):
    if not (is_open(cat) and cat.get("founding_member_live")):
        return "    <!-- The Founding Member offer shows only while purchases_open and founding_member_live are true (tools/pricing.json). -->"
    head, _, rest = cat["founding_member"].partition(": ")
    rest = html.escape(rest.rstrip("."))
    return f"""    <section class="section tight pr-founding-band" aria-label="Founding Member offer">
      <div class="container">
        <p class="pr-founding"><strong>{html.escape(head)}:</strong> {rest}<span class="mark-dot">.</span></p>
      </div>
    </section>"""


def block_faq(cat, region):
    return "\n".join(
        f"          <li><strong>{html.escape(f['q'], quote=False)}</strong><span>{html.escape(answer(f, region), quote=False)}</span></li>"
        for f in cat["faq"]
    )


def block_faq_ld(cat, region):
    entities = [
        {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": answer(f, region)}}
        for f in cat["faq"]
    ]
    return ld_script({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": entities})


def block_data(cat, region):
    cur = region["currency"]
    data = {
        "signup": cat["signup_url"],
        # The page's one currency: every sign-up link from it carries this.
        "currency": cur,
        "per": {i: per_label(cat, cur, i) for i in ("month", "year")},
        # Each price as the page writes it, so the script formats nothing itself. Add-ons are
        # priced by the month only, so the interval switch leaves them as written.
        "plans": {
            p["key"]: {
                "price": {i: money(cat, cur, n) for i, n in amounts(cat, p)[cur].items()},
                "billing": {i: billing(cat, p, i) for i in ("month", "year")},
            }
            for p in cat["plans"]
        },
    }
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f'  <script type="application/json" id="qt-pricing">{body}</script>'


BLOCKS = {
    "head": block_head,
    "faq-ld": block_faq_ld,
    "topbar": block_topbar,
    "regions": block_regions,
    "plans": block_plans,
    "compare": block_compare,
    "addons": block_addons,
    "enterprise": block_enterprise,
    "founding": block_founding,
    "faq": block_faq,
    "data": block_data,
}


def render(text, cat, region):
    for name, fn in BLOCKS.items():
        pat = re.compile(rf"(<!-- pricing:{name} [^>]*-->)\n.*?\n?([ \t]*<!-- /pricing:{name} -->)", re.S)
        if not pat.search(text):
            sys.exit(f"{PAGE}: no <!-- pricing:{name} --> block")
        text = pat.sub(lambda m: m.group(1) + "\n" + fn(cat, region) + "\n" + m.group(2), text, count=1)

    keys = {p["key"] for p in cat["plans"]}

    def fix(m):
        key = m.group(2)
        if key not in keys:
            sys.exit(f"{PAGE}: data-signup=\"{key}\" is not a plan in {DATA}")
        return f'{m.group(1)}href="{html.escape(signup(cat, key, region))}"'

    return re.sub(r'(<a [^>]*data-signup="([^"]+)" )href="[^"]*"', fix, text)


def site_footer(page_slug, consent):
    """The footer tools/build-footer.py writes for a page, so the two tools agree on it."""
    sys.dont_write_bytecode = True  # leave no tools/__pycache__ behind in the repository
    spec = importlib.util.spec_from_file_location("build_footer", os.path.join("tools", "build-footer.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.footer(page_slug, consent)


def once(text, old, new, what):
    if text.count(old) != 1:
        sys.exit(f"{PAGE}: expected {what} once ({old!r}), found it {text.count(old)} times")
    return text.replace(old, new)


def page_for(source, cat, region):
    """A region's whole page: pricing.html with the region's blocks, and for any region but
    the default, its own language, Pricing links and footer."""
    text = render(source, cat, region)
    home = default_region(cat)
    if region["key"] == home["key"]:
        return text
    text = once(text, f'<html lang="{home["lang"]}">', f'<html lang="{region["lang"]}">', "the page's language")
    # The header and the menu keep a visitor in the region: their Pricing link is this page.
    # (The global chooser link is /pricing?region=global, so it is not this exact address.)
    text = text.replace(f'href="{home["path"]}"', f'href="{region["path"]}"')
    consent = '<script src="/consent.js"' in text
    if len(FOOTER.findall(text)) != 1:
        sys.exit(f"{PAGE}: expected one site footer")
    return FOOTER.sub(lambda _: site_footer(slug(region), consent), text, count=1)


def check_page(text, cat, region):
    """Read a written page back: what a region's page must never get wrong. Its prices, the
    tax note after them, its offers and its sign-up links are all in its own currency; its
    canonical is its own address; it names every region's page as an alternate."""
    cur = region["currency"]
    sym = cat["currencies"][cur]["symbol"]
    tax = cat["currencies"][cur]["tax_note"]
    problems = []
    shown = re.findall(r"data-amount>([^<]*)<", text)
    if not shown or any(not a.startswith(sym) for a in shown):
        problems.append(f"a price not in {cur}: {sorted(set(a for a in shown if not a.startswith(sym))) or 'none shown'}")
    pers = [html.unescape(p) for p in re.findall(r"data-per>([^<]*)<", text)]
    if tax and any(tax not in p for p in pers):
        problems.append(f"a price without {tax!r} after it")
    if not tax and any("GST" in p for p in pers):
        problems.append("a price with GST after it")
    offered = set(re.findall(r'"priceCurrency": "([A-Z]{3})"', text))
    if offered != {cur}:
        problems.append(f"structured-data offers in {sorted(offered)}, not only {cur}")
    linked = set(re.findall(r"[?&](?:amp;)?currency=([A-Z]{3})", text))
    data = json.loads(re.search(r'<script type="application/json" id="qt-pricing">(.*?)</script>', text).group(1))
    if linked != {cur} or data["currency"] != cur:
        problems.append(f"sign-up links in {sorted(linked | {data['currency']})}, not only {cur}")
    canonical = re.findall(r'<link rel="canonical" href="([^"]+)">', text)
    if canonical != [page_url(region)]:
        problems.append(f"canonical {canonical}, not {page_url(region)}")
    alternates = re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', text)
    expected = [(r["hreflang"], page_url(r)) for r in cat["regions"]] + [("x-default", page_url(default_region(cat)))]
    if alternates != expected:
        problems.append(f"hreflang alternates {alternates}, not {expected}")
    if f'<html lang="{region["lang"]}">' not in text:
        problems.append(f'no <html lang="{region["lang"]}">')
    if "data-region=" in text or "pr-region" in text:
        problems.append("a region chooser on the page: the visitor's country picks the currency")
    if problems:
        sys.exit(f"{region['file']}: " + "; ".join(problems))


def check_redirects(cat):
    """vercel.json sends a visitor from each region's country to its page, unless the address
    carries ?region= (the global chooser link), and never permanently: the same address
    answers differently by country."""
    home = default_region(cat)
    if "region=" not in home["link"]:
        sys.exit(f"{DATA}: the global chooser link must carry ?region= or an Indian visitor cannot stay on it")
    rules = json.load(open("vercel.json", encoding="utf-8")).get("redirects", [])
    for r in cat["regions"]:
        if not r.get("country"):
            continue
        want = {"type": "header", "key": "x-vercel-ip-country", "value": r["country"]}
        found = [x for x in rules if x.get("source") == home["path"] and x.get("destination") == r["path"]
                 and want in (x.get("has") or []) and {"type": "query", "key": "region"} in (x.get("missing") or [])
                 and x.get("permanent") is False]
        if len(found) != 1:
            sys.exit(f"vercel.json: needs one temporary redirect from {home['path']} to {r['path']} when "
                     f"x-vercel-ip-country is {r['country']} and the query has no region")
        # And back: a visitor from elsewhere who lands on a region's page is sent to the
        # default page, so nobody sees a currency that is not theirs.
        back = [x for x in rules if x.get("source") == r["path"] and x.get("destination") == home["path"]
                and want in (x.get("missing") or []) and {"type": "query", "key": "region"} in (x.get("missing") or [])
                and x.get("permanent") is False]
        if len(back) != 1:
            sys.exit(f"vercel.json: needs one temporary redirect from {r['path']} to {home['path']} when "
                     f"x-vercel-ip-country is not {r['country']} and the query has no region")


def check_data(cat):
    for p in cat["plans"]:
        for cur in cat["currencies"]:
            if not isinstance(p["price"].get(cur), int):
                sys.exit(f"{DATA}: {p['key']} has no whole-number {cur} price")
        for name in ("portfolios", "ai_chat_messages"):
            if not isinstance((p.get("allowances") or {}).get(name), int):
                sys.exit(f"{DATA}: {p['key']} needs a whole-number allowances.{name}")
        # A plan with Deep Research runs says them in one of its lines; a plan with none (no
        # Deep Research tab) must not carry the figure.
        has_line = "{runs}" in "".join(p["features"])
        if p["deep_research_runs"]["value"] and not has_line:
            sys.exit(f"{DATA}: {p['key']} has no Deep Research line to put its runs in")
        if has_line and not p["deep_research_runs"]["value"]:
            sys.exit(f"{DATA}: {p['key']} has a Deep Research line and no runs to put in it")
        for line in features(p):
            # A card says what the plan gives you: no leftover mark, no dash standing in for a
            # sentence, and none of the words the data's licence does not allow.
            if "{" in line or "\u2014" in line or "\u2013" in line:
                sys.exit(f"{DATA}: {p['key']} line has a leftover mark or a dash: {line!r}")
            if any(w in line.lower() for w in ("licensed", "official", "real-time", "real time", "exchange data")):
                sys.exit(f"{DATA}: {p['key']} line calls data licensed, official, real-time or exchange data: {line!r}")
    keys = {p["key"] for p in cat["plans"]}
    # The Compare table: every row says what it is, a tab row names the plans that open it, an
    # add-on row names a priced add-on, and no tab is listed twice.
    seen = []
    priced = {i["key"] for i in cat["addons"]["items"]}
    for group in cat["compare"]["groups"]:
        for row in group["rows"]:
            what = f"{DATA}: compare row {row.get('name')!r}"
            if not row.get("name"):
                sys.exit(f"{DATA}: a compare row in {group['title']!r} has no name")
            if row.get("allowance"):
                if row["allowance"] not in ("portfolios", "ai_chat_messages", "deep_research_runs") or not row.get("desc"):
                    sys.exit(f"{what} needs a known allowance and a desc")
                continue
            if not row.get("tab"):
                sys.exit(f"{what} needs the tab it is")
            seen.append(row["tab"])
            if row.get("addon"):
                if row["addon"] not in priced:
                    sys.exit(f"{what} is an add-on the page gives no price for")
            elif not (row.get("desc") and row.get("plans") and set(row["plans"]) <= keys):
                sys.exit(f"{what} needs a desc and the plans that open it, by plan key")
    twice = sorted({t for t in seen if seen.count(t) > 1})
    if twice:
        sys.exit(f"{DATA}: the compare table lists a tab more than once: {twice}")
    for i in ("month", "year"):
        line = (cat.get("billing_lines") or {}).get(i) or ""
        if not line or any(w in line.lower() for w in ("billed", "cancel")):
            sys.exit(f"{DATA}: billing_lines.{i} must say the payment is one-time, with no 'billed' or 'cancel anytime'")
    known = cat["addons"]["catalogue"]
    for key, entry in known.items():
        if entry.get("offered") and not (entry.get("plans") and set(entry["plans"]) <= keys):
            sys.exit(f"{DATA}: add-on {key} must name the plans it is for, by plan key")
    for item in cat["addons"]["items"] + cat["addons"].get("also", []):
        key = item.get("key")
        if key is not None and not known.get(key, {}).get("offered"):
            sys.exit(f"{DATA}: the page shows add-on {key!r}, which the catalogue does not offer")
    for item in cat["addons"]["items"]:
        # A priced add-on needs a key, a line saying what it is, and a whole-number price in every currency.
        key = item.get("key")
        if key is None or not item.get("desc"):
            sys.exit(f"{DATA}: a priced add-on needs a key and a desc: {item.get('shown_as')!r}")
        for cur in cat["currencies"]:
            if not isinstance(known[key]["price"].get(cur), int):
                sys.exit(f"{DATA}: add-on {key} has no whole-number {cur} price")
    # The regions: one page each, in a currency on sale, exactly one of them the default (the
    # page edited by hand, at /pricing), and every FAQ answer written for every region.
    regions = cat.get("regions") or []
    fields = ("key", "path", "file", "currency", "lang", "hreflang", "label", "link", "title", "breadcrumb")
    for r in regions:
        missing = [f for f in fields if not r.get(f)]
        if missing:
            sys.exit(f"{DATA}: region {r.get('key')!r} needs {missing}")
        if r["currency"] not in purchasable(cat):
            sys.exit(f"{DATA}: region {r['key']} sells in {r['currency']}, which is not purchasable")
        if r["file"] != r["path"].lstrip("/") + ".html":
            sys.exit(f"{DATA}: region {r['key']}'s file {r['file']} is not the page at {r['path']} (cleanUrls)")
    for field in ("key", "path", "file", "hreflang", "link"):
        values = [r.get(field) for r in regions]
        if len(set(values)) != len(values):
            sys.exit(f"{DATA}: two regions share a {field}: {values}")
    defaults = [r for r in regions if r.get("x_default")]
    if len(defaults) != 1 or defaults[0]["file"] != PAGE:
        sys.exit(f"{DATA}: exactly one region must be x_default, and its file must be {PAGE}")
    for f in cat["faq"]:
        if isinstance(f["a"], dict) and set(f["a"]) != {r["key"] for r in regions}:
            sys.exit(f"{DATA}: the answer to {f['q']!r} must be written for every region, and only those")
    if not is_open(cat) and not (cat.get("cta_closed") and cat.get("closed_note")):
        sys.exit(f"{DATA}: purchases are closed, so cta_closed and closed_note are needed")


def main():
    check_only = "--check" in sys.argv[1:]
    cat = load_catalogue()
    check_data(cat)
    source = open(PAGE, encoding="utf-8").read()
    home = default_region(cat)
    if f'<html lang="{home["lang"]}">' not in source:
        sys.exit(f'{PAGE}: its <html lang> is not the default region\'s "{home["lang"]}"')
    unconfirmed = [f"{p['name']} {p['deep_research_runs']['value']}" for p in cat["plans"]
                   if not p["deep_research_runs"].get("confirmed")]
    if unconfirmed:
        print("note: Deep Research runs not yet confirmed by the founder: " + ", ".join(unconfirmed))
    check_redirects(cat)
    stale = []
    for region in cat["regions"]:
        path = region["file"]
        new = page_for(source, cat, region)
        check_page(new, cat, region)
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        if new == old:
            print(f"{path} {'matches' if check_only else 'already matches'} {DATA}")
        elif check_only:
            stale.append(path)
            print(f"{path} is out of date with {DATA}: run python3 tools/build-pricing.py")
        else:
            if os.path.dirname(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w", encoding="utf-8").write(new)
            print(f"{path} written from {DATA}")
    if stale:
        sys.exit(1)


if __name__ == "__main__":
    main()
