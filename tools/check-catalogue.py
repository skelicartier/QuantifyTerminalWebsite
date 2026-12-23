#!/usr/bin/env python3
"""Fail when the website's price list and the backend catalogue the console sells from differ.

The website is written from tools/pricing.json (tools/build-pricing.py). The console's welcome
and subscription pages are written from the backend's catalogue (account_api.commerce, served
as GET public/pricing; its shape is the backend's docs/PUBLIC_PRICING.md). A buyer reads one
and then pays on the other, so the two must agree on what is sold:

- each plan's name, tagline, badge, Deep Research runs, portfolios, trial and every price;
- each plan's tabs: the rows of the website's Compare plans table (`compare` in the data
  file) against the backend's `tabs`, named through its `tab_names`. Same tabs under each
  plan, the same name for each, every tab the backend names on the page once and only once;
  the order and the grouping are the website's own;
- the tabs sold as add-ons: each such row is a tab of the add-on it names;
- Enterprise;
- the add-ons on sale: key, name, monthly price in every currency, the plans each is for, and
  whether any can be bought at checkout (while none can, the website says "On request");
- what each priced add-on is: its line on the page against the backend's description;
- the market data packs while none is on sale: their status, and the page's line against the
  backend's label and description.

Not compared yet: the lines on the plan cards against the backend's `features`. The website's
cards say what a plan gives you ("Label: what it is"); the backend still carries its earlier
marketing lines, and is to take the website's. Until it does, comparing them would only fail,
so that comparison is switched off by COMPARE_FEATURE_LINES below. Turn it on when the backend
carries the same lines; from then on a change on either side fails here. What a plan opens is
held by the tab comparison either way, and that one is always on.

Not in the backend's public price list, so kept in step by hand: the monthly AI Chat messages.

    # the catalogue as the backend's code has it (no network, nothing written):
    python3 tools/check-catalogue.py --backend ../Quantify\\ Terminal/cloud/azure/account_function

    # the catalogue as the live service serves it, the Owner's edits included:
    python3 tools/check-catalogue.py --url https://<account api>/api/v1/public/pricing

Exit 0 when they agree, 1 with every difference listed when they do not, 2 when the
catalogue cannot be read. What the page says about buying while payments are off (the
buttons, the billing line) is the website's own and is not compared.
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request

DATA = os.path.join("tools", "pricing.json")

#: Compare each plan card's lines with the backend's `plans[].features`, word for word.
#: OFF while the backend still carries its earlier marketing lines (11 Dec 2026): the website's
#: lines are the ones the founder chose, and the backend is to be given the same text. Set this
#: to True once it has them. The tab-by-tab comparison below does not depend on this.
COMPARE_FEATURE_LINES = True

# Run inside the backend's own package, in a separate isolated interpreter, so this tool
# imports nothing from the backend into itself and writes nothing into its tree.
_BACKEND_DOCUMENT = r"""
import datetime, json, sys
sys.path.insert(0, sys.argv[1])
from account_api import commerce, commerce_routes, entitlements
doc = commerce_routes.pricing_document(
    commerce.Catalogue(), entitlements.DEFAULT_CATALOGUE,
    now=datetime.datetime.now(datetime.timezone.utc))
print(json.dumps(doc, ensure_ascii=False))
"""


def from_backend(path):
    # -B, not PYTHONDONTWRITEBYTECODE: -I ignores every PYTHON* variable, so the variable alone
    # let the backend's modules leave __pycache__ files in its tree.
    run = subprocess.run([sys.executable, "-I", "-B", "-c", _BACKEND_DOCUMENT, os.path.abspath(path)],
                         capture_output=True, text=True)
    if run.returncode != 0:
        print(f"could not build the backend catalogue from {path}:\n{run.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    return json.loads(run.stdout)


def from_url(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "qt-site-build"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.load(resp)
    except Exception as exc:  # noqa: BLE001 - any failure to read is "cannot check"
        print(f"could not read {url}: {exc}", file=sys.stderr)
        sys.exit(2)
    # The API wraps a success in an envelope; accept the document bare or wrapped.
    for key in ("data", "result"):
        if "plans" not in body and isinstance(body.get(key), dict):
            body = body[key]
    return body


def compare_rows(site):
    """The Compare plans table's tab rows, in page order: plan rows and add-on rows."""
    return [row for group in site["compare"]["groups"] for row in group["rows"] if row.get("tab")]


def site_tabs(site, plan):
    """{tab id: name} for the tabs the website's table ticks under a plan."""
    return {row["tab"]: row["name"] for row in compare_rows(site)
            if not row.get("addon") and plan["key"] in (row.get("plans") or [])}


def feature_lines(plan):
    """A plan card's lines as the page shows them (tools/build-pricing.py fills the same marks)."""
    fills = {
        "{runs}": plan["deep_research_runs"]["value"],
        "{portfolios}": plan["allowances"]["portfolios"],
        "{ai_chat}": plan["allowances"]["ai_chat_messages"],
    }
    lines = []
    for line in plan["features"]:
        for mark, n in fills.items():
            line = line.replace(mark, f"{n:,}")
        lines.append(line)
    return lines


def compare(site, doc):
    diffs = []

    def same(what, ours, theirs):
        if ours != theirs:
            diffs.append(f"{what}:\n    site:    {ours!r}\n    backend: {theirs!r}")

    months = site["yearly_months_charged"]
    tab_names = doc.get("tab_names") or {}
    plans = {p.get("slug"): p for p in doc.get("plans", [])}
    for plan in site["plans"]:
        key = plan["key"]
        theirs = plans.pop(key, None)
        if theirs is None:
            diffs.append(f"plan {key}: on the website, not sold by the backend")
            continue
        runs = plan["deep_research_runs"]["value"]
        same(f"{key} name", plan["name"], theirs.get("name"))
        same(f"{key} tagline", plan["tagline"], theirs.get("tagline"))
        same(f"{key} badge", plan.get("badge") or None, theirs.get("badge") or None)
        same(f"{key} Deep Research runs", runs, theirs.get("deep_research_runs"))
        same(f"{key} portfolios", plan["allowances"]["portfolios"], theirs.get("portfolios"))
        same(f"{key} trial days", plan.get("trial_days") or None, theirs.get("trial_days") or None)

        # The tabs: which ones the plan opens, from the Compare plans table. Always compared.
        # (What each is called is checked once for the whole table, further down.)
        ours = site_tabs(site, plan)
        unnamed = [t for t in theirs.get("tabs") or [] if t not in tab_names]
        if unnamed:
            diffs.append(f"{key} tabs: the backend opens tabs it gives no name for: {unnamed}")
        backend_tabs = set(theirs.get("tabs") or [])
        only_site = [t for t in ours if t not in backend_tabs]
        only_backend = sorted(backend_tabs - set(ours))
        if only_site:
            diffs.append(f"{key} tabs: ticked on the website, not in the backend's plan: {only_site}")
        if only_backend:
            diffs.append(f"{key} tabs: in the backend's plan, not ticked on the website: {only_backend}")

        # The card's lines against the backend's `features`: only once the backend carries the
        # website's lines (see COMPARE_FEATURE_LINES at the top of this file).
        if COMPARE_FEATURE_LINES:
            same(f"{key} feature lines", feature_lines(plan), theirs.get("features"))

        for cur, monthly in plan["price"].items():
            cells = (theirs.get("prices") or {}).get(cur) or {}
            for interval, amount in (("month", monthly), ("year", monthly * months)):
                cell = cells.get(interval) or {}
                same(f"{key} {cur} {interval} price (smallest unit)", amount * 100, cell.get("amount"))
    for slug in plans:
        diffs.append(f"plan {slug}: sold by the backend, not on the website")

    # The table as a whole: every tab the backend names is on the page once and only once,
    # under the backend's name for it, and a tab sold as an add-on is a tab of that add-on.
    rows = compare_rows(site)
    ids = [row["tab"] for row in rows]
    repeated = sorted({t for t in ids if ids.count(t) > 1})
    if repeated:
        diffs.append(f"compare table: tabs listed more than once: {repeated}")
    unknown = [t for t in ids if t not in tab_names]
    if unknown:
        diffs.append(f"compare table: tabs the backend does not name: {unknown}")
    missing = sorted(set(tab_names) - set(ids))
    if missing:
        diffs.append(f"compare table: tabs the backend names that the website leaves out: {missing}")
    addon_tabs = {a.get("key"): a.get("tabs") or [] for a in doc.get("addons", [])}
    for row in rows:
        if row["tab"] in tab_names:
            same(f"compare table: name of tab {row['tab']}", row["name"], tab_names[row["tab"]])
        if row.get("addon") and row["tab"] not in addon_tabs.get(row["addon"], []):
            diffs.append(f"compare table: tab {row['tab']} is shown as add-on {row['addon']}, "
                         f"which the backend does not sell it under")
    sold_as_addon = {t for tabs in addon_tabs.values() for t in tabs}
    not_shown = sorted(sold_as_addon - {row["tab"] for row in rows if row.get("addon")})
    if not_shown:
        diffs.append(f"compare table: tabs the backend sells as add-ons, not shown as add-ons: {not_shown}")

    trial = doc.get("trial") or {}
    if trial.get("on_signup") and not any(p.get("trial_days") for p in site["plans"]):
        diffs.append("trial: the backend starts a trial at sign-up; the website promises none")

    ent, theirs = site["enterprise"], doc.get("enterprise") or {}
    for field in ("name", "audience", "tagline", "features", "note", "contact_email"):
        same(f"enterprise {field}", ent.get(field), theirs.get(field))

    # Add-ons: key, name, monthly price in each currency, and the plans each is for.
    catalogue = site["addons"]["catalogue"]
    sold = {a.get("key"): a for a in doc.get("addons", [])}
    for key, addon in catalogue.items():
        theirs = sold.pop(key, None)
        if not addon.get("offered"):
            if theirs is not None:
                diffs.append(f"add-on {key}: on sale in the backend, held back on the website")
            continue
        if theirs is None:
            diffs.append(f"add-on {key}: on the website, not on sale in the backend")
            continue
        same(f"add-on {key} name", addon["name"], theirs.get("name"))
        same(f"add-on {key} plans", sorted(addon.get("plans") or []), sorted(theirs.get("plans") or []))
        for cur, monthly in addon["price"].items():
            cell = ((theirs.get("prices") or {}).get(cur) or {}).get("month") or {}
            same(f"add-on {key} {cur} monthly price (smallest unit)", monthly * 100, cell.get("amount"))
        # The website has one way of showing add-ons at a time: all "On request" (no button), or
        # all for sale. It must not say "On request" for one the checkout sells, or the reverse.
        same(f"add-on {key} can be bought at checkout", bool(site["addons"].get("purchasable")),
             bool(theirs.get("purchasable")))
    for key in sold:
        diffs.append(f"add-on {key}: on sale in the backend, not on the website")
    # What each priced add-on is, in the backend's words, so the page and the console describe
    # it alike (Options Chain's "US-listed stocks only" above all). The page may add the plan it
    # is for ("Terminal Pro only."), nothing else.
    descriptions = {a.get("key"): a.get("description") for a in doc.get("addons", [])}
    for item in site["addons"]["items"]:
        if item["key"] in descriptions:
            ours = item["desc"].removesuffix(" Terminal Pro only.")
            same(f"add-on {item['key']} description", ours, descriptions[item["key"]])
    # Every add-on the page shows a price for must be one the backend sells at that price.
    for item in site["addons"]["items"]:
        if not catalogue.get(item["key"], {}).get("offered"):
            diffs.append(f"add-on {item['key']}: priced on the page, not offered in the website's catalogue")

    packs = doc.get("data_packs") or {}
    if not packs.get("available"):
        same("market data packs", site["addons"].get("data_packs_status"), packs.get("status"))
        # The page's line for the packs is the backend's label and description, word for word
        # (12 Dec 2026: "Real-time exchange data" had been on both, and the data is not licensed as such).
        lines = [i.get("shown_as") for i in site["addons"].get("also", []) if i.get("data_packs")]
        words = ". ".join(w for w in (packs.get("label"), packs.get("description")) if w)
        same("market data packs line", lines, [words] if words else [])
    return diffs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--backend", help="the backend's cloud/azure/account_function directory")
    src.add_argument("--url", help="the live GET public/pricing URL")
    args = ap.parse_args()
    with open(DATA, encoding="utf-8") as f:
        site = json.load(f)
    doc = from_backend(args.backend) if args.backend else from_url(args.url)
    diffs = compare(site, doc)
    where = args.backend or args.url
    if diffs:
        print(f"{DATA} and the backend catalogue ({where}) differ in {len(diffs)} place(s):")
        for d in diffs:
            print("  - " + d)
        sys.exit(1)
    print(f"{DATA} matches the backend catalogue ({where})")


if __name__ == "__main__":
    main()
