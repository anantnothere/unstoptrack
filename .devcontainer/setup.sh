#!/usr/bin/env bash
# One-time setup when the Codespace is created: dependencies, database schema, demo data.
set -euo pipefail
cd "$(dirname "$0")/.."
source .devcontainer/env.sh

echo "== Installing backend dependencies =="
pip install --quiet -r backend/requirements-dev.txt

echo "== Waiting for PostgreSQL =="
ready=0
for i in $(seq 1 60); do
  if python -c "import psycopg,os; psycopg.connect(os.environ['DATABASE_URL']).close()" 2>/dev/null; then ready=1; break; fi
  sleep 2
done
if [ "$ready" != 1 ]; then
  echo "PostgreSQL did not become reachable at \$DATABASE_URL. Rebuild the Codespace (Command Palette > Codespaces: Rebuild Container)." >&2
  exit 1
fi

echo "== Creating tables and demo data (synthetic) =="
(cd backend && alembic upgrade head && python -m scripts.seed_demo --reset --no-train)

echo "== Installing frontend dependencies =="
(cd frontend && npm install --no-audit --no-fund)

echo "Setup complete."
