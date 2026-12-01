# Public URLs: in Codespaces each port gets its own https address; locally fall back to localhost.
if [ -n "${CODESPACE_NAME:-}" ]; then
  DOMAIN="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  export PUBLIC_API_URL="https://${CODESPACE_NAME}-8000.${DOMAIN}"
  export FRONTEND_URL="https://${CODESPACE_NAME}-3000.${DOMAIN}"
else
  export PUBLIC_API_URL="http://localhost:8000"
  export FRONTEND_URL="http://localhost:3000"
fi
export PUBLIC_TRACKER_URL="$PUBLIC_API_URL" PUBLIC_REDIRECT_URL="$PUBLIC_API_URL" CORS_ORIGINS="$FRONTEND_URL"
export DATABASE_URL="${DATABASE_URL:-postgresql://trusttrack:trusttrack@localhost:5432/trusttrack}"
export ENABLE_DEMO=true BACKEND_URL="http://localhost:8000"
