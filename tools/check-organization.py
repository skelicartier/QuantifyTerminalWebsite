"""Verify the site's company and founder identities without making network requests."""
import json
from pathlib import Path
import re
import struct
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://www.quantifyterminal.com/"
ORG = SITE + "#organization"
SCRIPT = re.compile(r'<script\s+type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def objects(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from objects(child)
    elif isinstance(value, list):
        for child in value:
            yield from objects(child)


pages = {}
for path in sorted(ROOT.rglob("*.html")):
    slug = path.relative_to(ROOT).with_suffix("").as_posix()
    pages[slug] = path.read_text(encoding="utf-8")

nodes = {}
for slug, html in pages.items():
    nodes[slug] = []
    for script in SCRIPT.findall(html):
        try:
            nodes[slug].extend(objects(json.loads(script)))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{slug}: invalid JSON-LD: {exc}") from exc


def one(slug, kind):
    matches = [item for item in nodes[slug] if item.get("@type") == kind]
    check(len(matches) == 1, f"{slug}: expected one {kind}, found {len(matches)}")
    return matches[0]


company = one("company", "Organization")
home = one("index", "Organization")
for key in ("name", "legalName", "foundingDate", "description", "logo", "founder", "sameAs"):
    check(company.get(key) and home.get(key) == company[key], f"home/company disagree on {key}")

logo = company["logo"]
check(logo["url"].startswith(SITE), "Use a canonical logo URL")
with (ROOT / logo["url"][len(SITE):]).open("rb") as image:
    header = image.read(24)
check(header.startswith(b"\x89PNG\r\n\x1a\n"), "Expected a PNG logo")
size = struct.unpack(">II", header[16:24])
check(size == (logo["width"], logo["height"]) and min(size) >= 112, "Check logo dimensions")

for page, items in nodes.items():
    for item in items:
        if item.get("@type") == "Organization":
            check(item.get("@id") == ORG, f"{page}: unlinked organization")
            for key in ("name", "url", "legalName", "telephone", "email"):
                if key in item:
                    check(item[key] == company[key], f"{page}: different organization {key}")
            if "logo" in item:
                check(item["logo"]["url"] == logo["url"], f"{page}: different logo")
        if "publisher" in item:
            check(item["publisher"].get("@id") == ORG, f"{page}: different publisher")

for slug, kind in [("company", "AboutPage"), ("contact", "ContactPage")]:
    page = one(slug, kind)
    check(page["@id"] == SITE + slug and page["mainEntity"]["@id"] == ORG,
          f"{slug}: main entity must be the company")
check(one("index", "SoftwareApplication")["publisher"]["@id"] == ORG, "Missing software publisher")

body = pages["company"].split("<main", 1)[1]
for fact in [company["legalName"], company["foundingDate"], company["identifier"]["value"],
             company["taxID"], company["email"], company["telephone"],
             *(company["address"][f] for f in ("streetAddress", "addressLocality", "addressRegion", "postalCode"))]:
    check(fact in body, f"Company details not shown on page: {fact}")
for url in company["sameAs"]:
    check(f'href="{url}"' in body, f"Missing official profile link: {url}")

people = {p["@id"]: p for p in nodes["founder"] if p.get("@type") == "Person"}
check(set(people) == {p["@id"] for p in company["founder"]}, "Check the list of founders")
for p in company["founder"]:
    person = people[p["@id"]]
    check(all(person.get(k) == p[k] for k in ("name", "jobTitle", "url")), p["name"])
    check(person["worksFor"]["@id"] == ORG, f"{p['name']}: check worksFor")
    fragment = urlsplit(p["url"]).fragment
    check(f'id="{fragment}"' in pages["founder"] and f'href="/founder#{fragment}"' in body,
          f"{p['name']}: missing founder link or anchor")

print(f"Checked JSON-LD on {len(pages)} pages, one organization, {len(people)} founders and {size[0]}px logo")
