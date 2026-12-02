#!/usr/bin/env python3
"""Fail when the website's price list and the backend catalogue the console sells from differ.

The website is written from tools/pricing.json (tools/build-pricing.py). The console's welcome
and subscription pages are written from the backend's catalogue (account_api.commerce, served
as GET public/pricing). A buyer reads one and then pays on the other, so the two must say the
same thing: plan names, taglines, badges, feature lines, Deep Research runs, every price, the
trial, Enterprise, and which add-ons are on sale at what price.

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
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    run = subprocess.run([sys.executable, "-I", "-c", _BACKEND_DOCUMENT, os.path.abspath(path)],
                         capture_output=True, text=True, env=env)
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


def compare(site, doc):
    diffs = []

    def same(what, ours, theirs):
        if ours != theirs:
            diffs.append(f"{what}:\n    site:    {ours!r}\n    backend: {theirs!r}")

    months = site["yearly_months_charged"]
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
        same(f"{key} features", [f.replace("{runs}", f"{runs:,}") for f in plan["features"]], theirs.get("features"))
        same(f"{key} Deep Research runs", runs, theirs.get("deep_research_runs"))
        same(f"{key} trial days", plan.get("trial_days") or None, theirs.get("trial_days") or None)
        for cur, monthly in plan["price"].items():
            cells = (theirs.get("prices") or {}).get(cur) or {}
            for interval, amount in (("month", monthly), ("year", monthly * months)):
                cell = cells.get(interval) or {}
                same(f"{key} {cur} {interval} price (smallest unit)", amount * 100, cell.get("amount"))
    for slug in plans:
        diffs.append(f"plan {slug}: sold by the backend, not on the website")

    trial = doc.get("trial") or {}
    if trial.get("on_signup") and not any(p.get("trial_days") for p in site["plans"]):
        diffs.append("trial: the backend starts a trial at sign-up; the website promises none")

    ent, theirs = site["enterprise"], doc.get("enterprise") or {}
    for field in ("name", "audience", "tagline", "features", "note", "contact_email"):
        same(f"enterprise {field}", ent.get(field), theirs.get(field))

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
        for cur, monthly in addon["price"].items():
            cell = ((theirs.get("prices") or {}).get(cur) or {}).get("month") or {}
            same(f"add-on {key} {cur} monthly price (smallest unit)", monthly * 100, cell.get("amount"))
    for key in sold:
        diffs.append(f"add-on {key}: on sale in the backend, not on the website")

    packs = doc.get("data_packs") or {}
    if not packs.get("available"):
        same("market data packs", site["addons"].get("data_packs_status"), packs.get("status"))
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
