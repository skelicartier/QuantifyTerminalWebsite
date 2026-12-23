#!/usr/bin/env python3
"""Check that the Content-Security-Policy in vercel.json lets every page's own inline scripts run.

    python3 tools/check-csp.py          # exit 1 naming each inline script the policy would block
    python3 tools/check-csp.py --print  # print the hash of every inline script

The policy allows scripts from this site, Google's tag (loaded by consent.js only after the
visitor accepts analytics), and each inline script by its SHA-256 hash, so a script injected
into a page cannot run. Editing an inline script changes its hash: run this, and put the new
hash in the policy's script-src. Structured data (application/ld+json, application/json) is
not executed and needs no hash. The investor deck (/deck and its PDF) is left out of the
policy so the browser's own PDF viewer is not affected; the other security headers still apply.
"""
import base64
import glob
import hashlib
import json
import re
import sys

INLINE = re.compile(r"<script(?P<attrs>[^>]*)>(?P<body>.*?)</script>", re.S)


def inline_scripts():
    # The root pages, the blog and the regional pages (in/pricing).
    for path in sorted(glob.glob("*.html")) + sorted(glob.glob("blog/*.html")) + sorted(glob.glob("in/*.html")):
        text = open(path, encoding="utf-8").read()
        for m in INLINE.finditer(text):
            attrs = m.group("attrs")
            if "src=" in attrs or re.search(r'type="application/(ld\+)?json"', attrs):
                continue
            digest = base64.b64encode(hashlib.sha256(m.group("body").encode("utf-8")).digest()).decode()
            yield path, f"'sha256-{digest}'"


def policy():
    cfg = json.load(open("vercel.json", encoding="utf-8"))
    for rule in cfg.get("headers", []):
        if rule.get("source", "").startswith("/((?!deck"):
            for h in rule["headers"]:
                if h["key"].lower() == "content-security-policy":
                    return h["value"]
    sys.exit("vercel.json has no Content-Security-Policy rule for the pages")


def main():
    found = list(inline_scripts())
    if "--print" in sys.argv[1:]:
        for path, h in found:
            print(path, h)
        return
    csp = policy()
    script_src = next((d for d in csp.split(";") if d.strip().startswith("script-src")), "")
    missing = [(p, h) for p, h in found if h not in script_src]
    if missing:
        for p, h in missing:
            print(f"{p}: inline script {h} is not in script-src")
        sys.exit(1)
    print(f"{len(found)} inline scripts, each allowed by its hash")


if __name__ == "__main__":
    main()
