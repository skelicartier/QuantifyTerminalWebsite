#!/usr/bin/env python3
"""Check the two legal documents before they are published.

    python3 tools/check-legal.py

The console records the version of the terms and of the privacy notice a person accepts at
sign-up (data-document-version on each page; the console's TERMS_VERSION and PRIVACY_VERSION;
the backend's published versions). A version is only a record of what someone agreed to if the
page carrying it is final. So this fails when:

- either page still holds a placeholder written as [UPPER CASE WORDS], which is how the drafts
  mark a fact only the founder or a lawyer can supply (the company's legal name, registered
  address, grievance officer, refund policy, governing-law city and the like);
- either page has no data-document-version, or more than one.

It prints each page's version, which must be the version the console and backend name in the
same release.
"""
import re
import sys

PAGES = ("terms.html", "privacy.html")
PLACEHOLDER = re.compile(r"\[(?:[A-Z][A-Z0-9'&;,:/ ()-]*?)(?::[^\]]*)?\]")
VERSION = re.compile(r'data-document-version="([^"]+)"')


def main():
    problems = []
    for path in PAGES:
        text = open(path, encoding="utf-8").read()
        versions = VERSION.findall(text)
        if len(versions) != 1:
            problems.append(f"{path}: expected one data-document-version, found {versions}")
        else:
            print(f"{path}: version {versions[0]}")
        shown = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        found = sorted(set(m.group(0) for m in PLACEHOLDER.finditer(shown)))
        for item in found:
            problems.append(f"{path}: placeholder still to fill: {item[:120]}")
    if problems:
        print("\n".join(problems))
        sys.exit(1)
    print("both legal documents are free of placeholders")


if __name__ == "__main__":
    main()
