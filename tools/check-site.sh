#!/bin/sh
# Every check the site must pass before main is pushed (pushing main is going live).
# Run from the site root:
#
#   QT_BACKEND=<repo>/cloud/azure/account_function sh tools/check-site.sh
#
# QT_PRICING_URL=<live public/pricing URL> may stand in for QT_BACKEND, to compare with the
# catalogue as the live service serves it. A check whose input is not given counts as failed:
# the site is not checked until everything is.
failed=""
run() {
  name="$1"; shift
  echo "== $name"
  if "$@"; then :; else failed="$failed $name"; fi
}

run pricing python3 tools/build-pricing.py --check
run consent python3 tools/check-analytics-consent.py
run footer python3 tools/build-footer.py --check
run links python3 tools/check-links.py
run organization python3 tools/check-organization.py
run csp python3 tools/check-csp.py
run legal python3 tools/check-legal.py

echo "== sitemap"
if python3 tools/build-sitemap.py && git diff --quiet -- sitemap.xml; then :; else
  echo "sitemap.xml was out of date (now rewritten): review and commit it"; failed="$failed sitemap"
fi

if [ -n "${QT_BACKEND:-}" ]; then
  run catalogue python3 tools/check-catalogue.py --backend "$QT_BACKEND"
elif [ -n "${QT_PRICING_URL:-}" ]; then
  run catalogue python3 tools/check-catalogue.py --url "$QT_PRICING_URL"
else
  echo "== catalogue: set QT_BACKEND or QT_PRICING_URL"; failed="$failed catalogue"
fi

# The per-source rights table on /data-rights is gone: it named market-data suppliers, and the
# public site no longer does (93bf450, 19 Dec 2026). Its check went with it.

if [ -n "$failed" ]; then
  echo "FAILED:$failed"
  exit 1
fi
echo "every check passed"
