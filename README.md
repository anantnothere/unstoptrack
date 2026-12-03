# Unstop TrustTrack

Affiliate campaign management, referral attribution, first-party conversion pixels and admin-only fraud intelligence.

* **Backend:** FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL · scikit-learn · XGBoost
* **Frontend:** Next.js 15 · React 19 · TypeScript · Tailwind CSS 4 · shadcn-style UI · Recharts · Lucide
* **Tracking:** `tracking/trusttrack.js` with a pixel receiver and redirect service

```
trusttrack/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app, security headers, /health
│   │   ├── config.py            all settings from environment variables
│   │   ├── models.py            25 tables (users … tracker_versions)
│   │   ├── security.py          bcrypt, JWT sessions, signed Click IDs, IP hashing, UA parsing, rate limiter
│   │   ├── deps.py              backend-enforced role checks + CSRF guard
│   │   ├── serializers.py       explicit output shapes (partner views omit all risk data)
│   │   ├── routers/             auth, admin_core, admin_campaigns, admin_ops, admin_partners, admin_team, portal (+agency), tracking, demo
│   │   ├── services/            tracking (attribution engine), commission, access, analytics,
│   │   │                        fraud_rules, fraud_analysis, fraud_ml, synthetic, snippets
│   │   └── demo_site/           synthetic Unstop sandbox pages (ENABLE_DEMO only)
│   ├── alembic/                 migrations 0001–0004
│   ├── scripts/                 bootstrap, seed_demo, run_fraud_analysis, train_model
│   ├── tests/                   pytest suite (42 tests, real PostgreSQL)
│   ├── Dockerfile · requirements.txt · .env.example
├── frontend/
│   ├── src/app/                 /login /register /forgot-password /reset-password /accept-invite
│   │                            /admin/* (12 sections) · /partner/* · /agency/*
│   ├── src/views/               admin campaign form, shared partner/agency portal views
│   ├── src/components/          design system (tokens in globals.css), app shell, charts, network motif
│   ├── e2e/                     Playwright: acceptance flow, partner management/impersonation, tracker (10 tests)
│   └── vercel.json · .env.example
├── tracking/
│   ├── trusttrack.js            ← the script Unstop installs
│   └── pixels/                  signup, event-registration, competition-registration, application, payment (.html)
├── docs/                        integration guide, architecture, API reference, deployment
├── render.yaml                  Render blueprint (API + hourly fraud cron + Postgres)
└── scripts/run_tests.sh
```

## What's implemented

| Area | Status |
|---|---|
| Auth: register (partner or agency), approval, login, logout, logout-all, forgot/reset password, agency member invites, role routing | ✅ |
| Roles: Super Admin, Partner, Agency, Agency Member, with backend enforcement and IDOR protection (404 for others' resources) | ✅ |
| Campaigns: full form, visibility (public, private, invite-only, direct), bulk assignment, invites, status, archive and delete, audited destination changes | ✅ |
| Commission: fixed, percentage (with cap) and tiered rules per event, per campaign | ✅ |
| Marketplace and applications: apply, withdraw, re-apply, under review, approve or reject with internal notes | ✅ |
| Referral links: unique per partner × campaign × channel, server-side resolution, allow-listed destinations | ✅ |
| QR codes: separate tracked channel, PNG and SVG download, copy and share | ✅ |
| Redirect: rate limiting, bot filtering, duplicate and flood signals, signed Click IDs | ✅ |
| `trusttrack.js`: capture, first-party storage plus cookie mirror, URL clean-up, append-only history, consent mode, expiry, de-duplication, retry and offline queue, async stub queue, debug mode, versioned URL | ✅ |
| Pixel receiver: GIF and JSON, every outcome logged, idempotent, first-click and last-click models, caps and budget under row lock | ✅ |
| Earnings: pending → approved → paid, rejected or reversed, clawbacks, payout batches, mark paid or failed, statements | ✅ |
| Dashboards: admin (12 sections), partner, agency (team view, members), filters, charts, live polling | ✅ |
| Fraud: 10+ real-time rules, batch analysis (peer statistics, Isolation Forest, agency, campaign, probing), cases with evidence, notes, actions and audit | ✅ |
| ML: synthetic generator (100k), feature engineering, XGBoost + Isolation Forest, metrics, model registry in Postgres, per-feature explanations | ✅ (synthetic-only, advisory) |
| Tracking & Pixels admin: snippets, versions, verification only from received events, request log, tester | ✅ |
| Server-to-server postback (`/postback`): secret keys (hash-stored, revocable), same attribution/dedup/fraud pipeline, de-duplicated against the pixel ([guide](docs/UNSTOP_SERVER_POSTBACK_GUIDE.md)) | ✅ |
| Reports: CSV and XLSX for conversions, clicks, partners and payouts (formula-injection safe) | ✅ |
| Partner Management: searchable/filterable/sortable directory, CSV export, full profile (sections A–G), audited edit with confirmation, email-change verification, manual phone verification, internal notes, assign/remove/restrict campaigns | ✅ |
| Account lifecycle: approve, reject, suspend, reactivate, soft remove (with impact preview + typed confirmation), restore; campaign eligibility re-checked, revoked access never silently regained | ✅ |
| Admin impersonation ("Login as Partner"): reason required, server-side time-limited session, View only / Support–Manage modes, confirmation for sensitive actions, banner, exit, every action logged as the admin | ✅ |
| Mini Admins: 18 independent partner-management permissions + campaign scope, managed in Settings › Admin team; revocation applies on the next request | ✅ |
| Settings: risk thresholds, review policy, click rules, retention purge, event types, users, audit log | ✅ |
| Synthetic Unstop sandbox: landing, signup, event, competition, application, payment, pixel tester | ✅ |

## Not implemented, or needs your input

* **Real Unstop integration.** Event placement must be mapped by Unstop's team (see the integration guide). Everything was tested against the synthetic sandbox.
* **Email delivery** needs `SMTP_*`. Without it, reset and invite links are logged and, in dev only, shown in the UI.
* **Payout execution** is record-keeping only (batch, mark paid with UTR). There's no bank or UPI API integration.
* **ML models** are trained and evaluated on synthetic data only and are labelled `synthetic_only_not_validated`. Retrain on reviewed case outcomes before relying on them. Rules remain the baseline.
* **Live updates** use polling (configurable), not WebSockets.
* **Geo:** only country or region from CDN headers (`cf-ipcountry`, `x-vercel-ip-country`). No GeoIP database is bundled.
* **Rate limiting** is per process. Add a shared limiter or WAF rule when running several instances.
* **Admin management:** the Main Admin comes from `ADMIN_EMAIL`/`ADMIN_PASSWORD`. Mini Admins are created in Settings › Admin team. There's no UI for adding a second Main Admin.
* **Google sign-in** does not exist in TrustTrack (password accounts only), so profiles show it as not enabled and nothing can alter a Google identity.
* **Date of birth / gender / profile photo upload** are not collected at onboarding (shown as "Not collected"); a photo can be set by URL.
* **Phone verification** has no SMS provider; it is a recorded manual procedure.
* **Not deployed.** I had no Vercel or Render credentials. The Docker image could not be built inside this sandbox because build containers have no network; its start sequence was run natively. It has **not** been load-tested, so don't treat it as production-proven yet.

## Run it in your browser (GitHub Codespaces)

No installs needed. On the repository page click **Code → Codespaces → Create codespace on main**.
The first start takes about 5–8 minutes. It installs everything, creates a PostgreSQL database and loads synthetic demo data.
The website then opens on port **3000**; sign in with the demo credentials below.

* To test a referral link in a private/incognito window, open the **Ports** tab, right-click port **8000** → *Port Visibility* → **Public**.
* Logs: `/tmp/trusttrack-api.log` and `/tmp/trusttrack-web.log`. Restart both servers with `bash .devcontainer/start.sh`.
* Stop the codespace when you're done (github.com/codespaces → ⋯ → Stop) to save your free hours.

## Local development

```bash
createdb trusttrack && createdb trusttrack_test        # PostgreSQL 14+
```

```bash
cd backend && pip install -r requirements-dev.txt
```

```bash
alembic upgrade head
```

```bash
python -m scripts.seed_demo --reset    # ~1 min: demo users, 5 campaigns, 100k synthetic clicks, model
```

```bash
uvicorn app.main:app --port 8000 --reload
```

```bash
cd frontend && npm install && npm run dev
```

Open <http://localhost:3000>. The backend defaults to `postgresql://trusttrack:trusttrack@localhost:5432/trusttrack`; override it with `DATABASE_URL`.

### Development credentials (local only, created by `seed_demo`, refused when `ENABLE_DEMO=false`)

| Role | Email | Password |
|---|---|---|
| Main Admin (super admin) | admin@trusttrack.dev | Admin@12345 |
| Mini Admin (view + view-only impersonation, scope: Unstop Hackathon 2027) | mini@trusttrack.dev | MiniAdmin@123 |
| Partner | rahul@trusttrack.dev (also priya, arjun, sneha, karan, ananya, vikram, meera, rohan) | Partner@123 |
| Partner awaiting approval | isha@trusttrack.dev | Partner@123 |
| Agency owner | agency1@trusttrack.dev, agency2@… | Agency@123 |
| Agency member | aditi@, dev@, nikhil@, pooja@trusttrack.dev | Agency@123 |

All seeded activity is **synthetic** (`is_synthetic = true`). Dashboards can filter it out ("Real data only").

## Tests

```bash
./scripts/run_tests.sh
```

* **Backend:** `cd backend && pytest` (42 tests against `trusttrack_test`, including all 15 partner-management acceptance tests). Covers the 30-step mandatory flow, expired campaigns and windows, suspended partners, invalid codes, missing or forged Click IDs, missing event IDs, invalid events, duplicates, QR redirects, open-redirect blocking, first-click model, caps, percentage and tiered commission, CSRF, role and IDOR checks, agency member scope, payouts, clawbacks, fraud rules, single-signal cap, model training and scoring.
* **Browser:** `cd frontend && npx playwright test` (needs the API with the demo seed and the frontend running). The acceptance test drives the UI and the real tracker end to end. The tracker tests cover queueing, capture, consent, expiry, bot UAs, click history and offline retry. Set `PW_CHROMIUM_PATH` if Playwright's bundled browser isn't installed.

## End-to-end demo (manual)

1. Sign in as admin → **Campaign Management → New campaign**. Set the destination to `http://localhost:8000/demo`, status *active*, visibility *public*. Add **signup ₹5** and **event registration ₹15**.
2. Register two partners at `/register`. As admin, approve both under **Partners**.
3. Partner A → **Campaign Marketplace** → apply. Admin → **Applications** → approve. Admin → campaign → **Assign partners** → partner B (direct).
4. Each partner → **My Campaigns → Generate referral link**. The links differ. **QR Codes** shows the downloadable QR.
5. Open link A in an incognito window and link B in another browser. Each lands on the sandbox with its own Click ID, shown in the debug panel at bottom right.
6. Window A → *Sign up* → submit. Window B → *Event* → register. Each panel logs the event.
7. The partner dashboards update within seconds, each showing only their own conversion (pending). **Admin → Conversions** shows both, attributed to the right partner and campaign. **Fraud Intelligence** shows any flags. Approve them, then **Earnings & Payouts → Create payout batch → Mark paid**.

## Tracker installation (what Unstop adds)

```html
<script>
  window.TrustTrackConfig = { endpoint: "https://tracker.yourdomain.com", cookieDomain: ".unstop.com" };
  window.TrustTrack = window.TrustTrack || { q: [], track: function () { this.q.push(arguments); } };
</script>
<script src="https://tracker.yourdomain.com/v1/trusttrack.js" async></script>
```

```js
TrustTrack.track("signup_completed",                   { dedupe_key: <UNSTOP_USER_ID> });
TrustTrack.track("event_registration_completed",       { dedupe_key: <UNSTOP_REGISTRATION_ID> });
TrustTrack.track("competition_registration_completed", { dedupe_key: <UNSTOP_REGISTRATION_ID> });
TrustTrack.track("application_submitted",              { dedupe_key: <UNSTOP_APPLICATION_ID> });
TrustTrack.track("payment_completed",                  { dedupe_key: <UNSTOP_ORDER_ID>, value: <AMOUNT_INR> });
```

Full details are in [docs/UNSTOP_TECHNICAL_PIXEL_INTEGRATION_GUIDE.md](docs/UNSTOP_TECHNICAL_PIXEL_INTEGRATION_GUIDE.md). Deployment steps are in [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md), and the design is described in [docs/TRACKING_ARCHITECTURE.md](docs/TRACKING_ARCHITECTURE.md) and [docs/API_AND_TRACKING_REFERENCE.md](docs/API_AND_TRACKING_REFERENCE.md).

## Brand note

Colours (`#FFB900`, `#174A80`, `#356B76`, …) are implementation choices inspired by Unstop's visual identity. They are not verified official brand specifications and live as tokens in `frontend/src/app/globals.css`. No reference image was attached to the request, so the network motif is an original interpretation. The demo sandbox is clearly labelled as synthetic and doesn't copy unstop.com.
