#!/usr/bin/env bash
# Runs the backend suite (pytest, against TEST_DATABASE_URL) and, if the API and frontend are
# running locally with demo data, the browser suite (Playwright).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "== Backend tests =="
(cd "$ROOT/backend" && python -m pytest -q)

if curl -sf "${API_URL:-http://localhost:8000}/health" >/dev/null && curl -sf "${E2E_BASE_URL:-http://localhost:3000}/login" >/dev/null; then
  echo "== Browser tests (Playwright) =="
  (cd "$ROOT/frontend" && npx playwright test --trace off)
else
  echo "== Browser tests skipped: start the API (:8000, ENABLE_DEMO=true, demo seed) and frontend (:3000) first =="
fi
