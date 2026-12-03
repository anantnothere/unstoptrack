# TrustTrack Deployment Guide

Target: **frontend on Vercel**, **API + tracker on Render** (Docker), **managed PostgreSQL** (Render Postgres or any PG ≥ 14).

```
                 ┌──────────────── Vercel ────────────────┐
 Admin/partners ─▶ trusttrack.yourdomain.com  (Next.js)    │
                 │   /api/*  ── rewrite ──▶ Render API      │  (first-party cookie)
                 └─────────────────────────────────────────┘
                 ┌──────────────── Render ─────────────────┐
 Visitors ───────▶ go.yourdomain.com/r/<code>    (redirect)│
 Unstop pages ───▶ tracker.yourdomain.com/v1/trusttrack.js │  one web service,
                 │ tracker.yourdomain.com/pixel.gif         │  two custom domains
                 │ cron: hourly fraud analysis              │
                 └──────────────┬──────────────────────────┘
                                ▼
                        Managed PostgreSQL
```

## Quick path (free plans, ~20 minutes)

1. **Render:** dashboard.render.com → **New → Blueprint** → select this repo. Enter `ADMIN_EMAIL` and `ADMIN_PASSWORD` when asked, then click **Apply**. This creates the database and the API; secrets are generated and the public address is detected automatically (`RENDER_EXTERNAL_URL`).
2. **Check** `https://<service>.onrender.com/health` shows `"status":"ok"`.
3. **Vercel:** vercel.com → **Add New → Project** → import this repo → Root Directory **`frontend`** → env `BACKEND_URL=https://<service>.onrender.com` → **Deploy**.
4. Sign in on the Vercel URL with `ADMIN_EMAIL` / `ADMIN_PASSWORD`.

**Free-plan limits:** the web service sleeps after 15 minutes idle (the first click after that waits ~50 s), and the free database expires after 30 days. Before Unstop installs the tracker, upgrade both plans and add a custom domain (§2). The hourly fraud-analysis cron is not included on the free blueprint; use *Fraud Intelligence → Run analysis now*. Real-time fraud rules always run. On a 512 MB instance, train the advisory ML model from a machine with more memory, or skip it: rules work without it.

The sections below describe the full, manual configuration.

## 1. Database

Create a managed PostgreSQL instance. Note the connection string. `postgres://` and `postgresql://` URLs are both accepted; the app switches the driver to psycopg 3.

Migrations run automatically when the API container starts (`alembic upgrade head`). To run them manually:

```bash
cd backend && DATABASE_URL=... alembic upgrade head
```

## 2. Backend on Render

**Option A: Blueprint.** Push the repository to GitHub, then in Render choose **New → Blueprint** and select the repo. `render.yaml` creates:

* `trusttrack-db` (PostgreSQL)
* `trusttrack-api` (Docker web service, health check `/health`)
* `trusttrack-fraud-analysis` (hourly cron: `python -m scripts.run_fraud_analysis`)
* `trusttrack-secrets` env group, with `SECRET_KEY`, `CLICK_ID_SECRET` and `IP_HASH_SALT` generated

**Option B: manual.** Create a Docker web service with root directory `.`, Dockerfile `backend/Dockerfile` and health check path `/health`.

Set these environment variables. `backend/.env.example` lists every option.

| Variable | Example | Notes |
|---|---|---|
| `ENVIRONMENT` | `production` | Enables strict checks. The app refuses to start without strong secrets. |
| `DATABASE_URL` | from the DB | |
| `SECRET_KEY`, `CLICK_ID_SECRET`, `IP_HASH_SALT` | 64 random chars each | Rotating `CLICK_ID_SECRET` invalidates outstanding Click IDs |
| `PUBLIC_API_URL` | `https://tracker.yourdomain.com` | |
| `PUBLIC_TRACKER_URL` | `https://tracker.yourdomain.com` | Shown in installation snippets |
| `PUBLIC_REDIRECT_URL` | `https://go.yourdomain.com` | Base of every referral link and QR code. **Choose it once:** printed QR codes depend on it. |
| `FRONTEND_URL` | `https://trusttrack.yourdomain.com` | Used in reset and invite emails |
| `CORS_ORIGINS` | `https://trusttrack.yourdomain.com` | |
| `ALLOWED_DESTINATION_HOSTS` | `unstop.com,www.unstop.com` | Campaigns can only redirect here |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | | First super admin, created once when none exists. Remove after first boot if you like. |
| `SMTP_*` | | Optional. Without it, reset and invite links are only logged. |
| `ENABLE_DEMO` | `false` | Sandbox and demo seed. Forced off in production. |

Add **two custom domains** to the web service, `tracker.yourdomain.com` and `go.yourdomain.com`, and create the DNS records Render shows you. Render terminates TLS. `TRUST_PROXY_HEADERS=true` (the default) makes the app read the client IP from `X-Forwarded-For`.

The container start command runs `alembic upgrade head`, then `python -m scripts.bootstrap` (event types, tracker version, first admin), then `uvicorn` with `WEB_CONCURRENCY` workers (default 2).

## 3. Frontend on Vercel

1. **New Project** → import the repo → **Root Directory: `frontend`** (Next.js is auto-detected).
2. Environment variables:
   * `BACKEND_URL=https://tracker.yourdomain.com` (or the Render `onrender.com` URL). It is used by the `/api/*` rewrite at build and run time.
   * Optional: `NEXT_PUBLIC_REFRESH_MS=10000`.
3. Add the domain `trusttrack.yourdomain.com`.

The browser only talks to the Vercel origin. Session cookies are first-party, `httpOnly`, `SameSite=Lax` and `Secure`. No cross-site cookies are needed.

## 4. The tracker URL Unstop installs

```
https://tracker.yourdomain.com/v1/trusttrack.js
```

It is served by the API service from `tracking/trusttrack.js`, which the Docker build copies to `/app/tracking`. **Versioning:**

* Non-breaking change: edit `tracking/trusttrack.js`, bump `VERSION` inside it and `tracker_version` in `backend/app/config.py`, then deploy. `/v1/` caches for 1 hour, and `scripts/bootstrap.py` records the new version and its SHA-256 in `tracker_versions`, which is visible in Admin › Tracking & Pixels.
* Breaking change: add a `/v2/trusttrack.js` route and ask Unstop to switch.
* Optional: put a CDN such as Cloudflare in front of `tracker.` with "respect origin cache headers". Never cache `/pixel.gif` or `/r/*`; they send `no-store`.

## 5. Post-deploy checklist

```bash
curl -s https://tracker.yourdomain.com/health
```

Expect `{"status":"ok","database":"ok","tracker_script":"ok",...}`.

```bash
curl -sI https://tracker.yourdomain.com/v1/trusttrack.js | grep -i x-trusttrack-version
```

```bash
curl -s "https://tracker.yourdomain.com/pixel.json?event=signup_completed&test=1"
```

Expect `{"status":"test_received",...}`.

Then:

1. Sign in at `https://trusttrack.yourdomain.com` with `ADMIN_EMAIL`. You are taken to **Security** to set up
   two-step sign-in (authenticator app). Every admin account must have it in production; save the recovery codes.
2. Admin › Tracking & Pixels: copy the snippets and send `docs/UNSTOP_TECHNICAL_PIXEL_INTEGRATION_GUIDE.md` to Unstop.
3. Run a staging attribution test as described in §9 of that guide.

## 6. Monitoring and operations

* **Health:** `/health` returns 503 when the DB or the tracker file is unavailable, and Render restarts or alerts on it. It also reports `last_pixel_event`, so you can alert when no pixel arrives for N hours during business time.
* **Logs:** structured application logs on stdout, slow-request warnings (>1.5 s) and full tracebacks for unhandled errors. The client only ever gets `{"detail": "Internal server error"}`.
* **Pixel quality:** Admin › Tracking & Pixels shows accepted, duplicate and failed counts per event, plus a request log filterable by outcome.
* **Fraud:** the hourly cron runs batch analysis. Admins can also run it from Fraud Intelligence. Retrain the advisory model from the Models tab.
* **Backups:** enable automated backups / PITR on the managed database.
* **Privacy:** run Admin › Settings › *Run retention purge* periodically, or schedule it.
* **Two-step sign-in:** required for Main and Mini Admins when `ENVIRONMENT=production`
  (override with `REQUIRE_ADMIN_2FA=false`, not recommended). The Main Admin resets a Mini Admin's from
  *Mini admins › Reset two-step*. If the Main Admin loses their phone and recovery codes, open Render › the
  service › **Shell** and run `python -m scripts.reset_2fa admin@yourdomain.com`.
* **Lockout:** 5 wrong passwords or codes lock that sign-in for 15 minutes (unknown emails behave the same way,
  so accounts can't be discovered). A password reset, or the Main Admin setting a new password, lifts it.
* **Rate limiting:** limits are per instance. For multiple instances or high traffic, add a shared limit at the CDN/WAF for `/r/*` and `/pixel.gif`.

## 7. Local development

```bash
# Postgres (any local install or Docker)
createdb trusttrack && createdb trusttrack_test
```

```bash
cd backend && pip install -r requirements-dev.txt
```

```bash
alembic upgrade head
```

```bash
python -m scripts.seed_demo --reset          # synthetic data + demo users (local only)
```

```bash
uvicorn app.main:app --port 8000 --reload
```

```bash
cd frontend && npm install && npm run dev     # http://localhost:3000 (BACKEND_URL defaults to :8000)
```

Run every test with `./scripts/run_tests.sh` from the repository root.
