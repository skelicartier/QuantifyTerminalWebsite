#!/bin/sh
# Every check the site must pass before main is pushed (pushing main is going live).
# Run from the site root:
#
#   QT_BACKEND=<repo>/cloud/azure/account_function \
#   QT_DESKTOP=<desktop release checkout> QT_DESKTOP_PYTHON=<its venv python> \
#   sh tools/check-site.sh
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

if [ -n "${QT_DESKTOP:-}" ]; then
  site="$(pwd)"
  run rights-table sh -c "cd \"$QT_DESKTOP\" && PYTHONDONTWRITEBYTECODE=1 \"${QT_DESKTOP_PYTHON:-python3}\" tools/data_rights_web.py --site \"$site\" --check"
else
  echo "== rights-table: set QT_DESKTOP (and QT_DESKTOP_PYTHON)"; failed="$failed rights-table"
fi

if [ -n "$failed" ]; then
  echo "FAILED:$failed"
  exit 1
fi
echo "every check passed"
