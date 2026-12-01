#!/usr/bin/env bash
# Starts the API (port 8000) and the website (port 3000) in the background on every Codespace start.
cd "$(dirname "$0")/.."
source .devcontainer/env.sh
pkill -f "uvicorn app.main:app" 2>/dev/null || true
pkill -f "next dev" 2>/dev/null || true
(cd backend && nohup uvicorn app.main:app --host 0.0.0.0 --port 8000 > /tmp/trusttrack-api.log 2>&1 &)
(cd frontend && nohup npm run dev -- --hostname 0.0.0.0 > /tmp/trusttrack-web.log 2>&1 &)
echo "TrustTrack is starting:"
echo "  Website: $FRONTEND_URL   (log: /tmp/trusttrack-web.log)"
echo "  API:     $PUBLIC_API_URL (log: /tmp/trusttrack-api.log)"
