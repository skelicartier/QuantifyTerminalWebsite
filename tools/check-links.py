#!/usr/bin/env python3
"""Check that every link and asset a page names on this site resolves.

    python3 tools/check-links.py

Every root-relative href or src in every page (and every link to www.quantifyterminal.com)
must be a file on disk, a page served without .html (cleanUrls), or a redirect or rewrite in
vercel.json. A link to #id on the same page must have an element with that id. Exits 1
naming each broken link. Links to other sites are not fetched.
"""
import glob
import json
import os
import re
import sys
from urllib.parse import urlsplit, unquote

SITE = "www.quantifyterminal.com"
ATTR = re.compile(r'\s(?:href|src|poster)="([^"]+)"')
IDS = re.compile(r'\sid="([^"]+)"')


def routes():
    cfg = json.load(open("vercel.json", encoding="utf-8"))
    return {r["source"] for r in cfg.get("redirects", []) + cfg.get("rewrites", [])}


def resolves(path, known):
    path = unquote(path)
    if path in ("", "/") or path in known:
        return True
    local = path.lstrip("/")
    return os.path.isfile(local) or os.path.isfile(local + ".html") or os.path.isfile(os.path.join(local, "index.html"))


def main():
    known = routes()
    # The root pages, the blog and the regional pages (in/pricing).
    pages = sorted(glob.glob("*.html")) + sorted(glob.glob("blog/*.html")) + sorted(glob.glob("in/*.html"))
    broken = []
    count = 0
    for page in pages:
        text = re.sub(r"<!--.*?-->", "", open(page, encoding="utf-8").read(), flags=re.S)
        ids = set(IDS.findall(text))
        for link in ATTR.findall(text):
            link = link.replace("&amp;", "&")
            parts = urlsplit(link)
            if parts.scheme in ("mailto", "tel", "data", "javascript"):
                continue
            if parts.netloc and parts.netloc != SITE:
                continue
            count += 1
            if not parts.netloc and not parts.path and parts.fragment:
                if parts.fragment not in ids and parts.fragment != "cookie-settings":
                    broken.append(f"{page}: #{parts.fragment} has no element with that id")
                continue
            if not parts.path.startswith("/") and not parts.netloc:
                path = os.path.normpath(os.path.join("/" + os.path.dirname(page), parts.path))
            else:
                path = parts.path
            if not resolves(path, known):
                broken.append(f"{page}: {link}")
    if broken:
        print("\n".join(broken))
        sys.exit(1)
    print(f"{count} links on {len(pages)} pages: every one resolves")


if __name__ == "__main__":
    main()
