# TrustTrack Tracking Architecture

## Components (one engine, not five)

| Component | Where | Responsibility |
|---|---|---|
| Global tracker | `tracking/trusttrack.js`, served at `/v1/trusttrack.js` | Capture and store Click IDs, build and send event pixels, de-duplicate, retry |
| Redirect service | `GET /r/{code}` (`backend/app/services/tracking.py::handle_redirect`) | Resolve referral code → partner + campaign, validate, issue Click ID, 302 |
| Pixel receiver | `GET /pixel.gif` (and `/pixel.json` for debug) | Validate, de-duplicate, attribute, commission, fraud scoring |
| Attribution engine | `handle_pixel` | Choose the attributable click (window, model), enforce caps and budget |
| Commission engine | `services/commission.py` | Fixed, percentage and tiered rules, plus status transitions with ledger |
| Fraud engine | `services/fraud_rules.py`, `fraud_analysis.py`, `fraud_ml.py` | Real-time rules, batch anomaly detection, advisory ML |
| Event types | `conversion_event_types` table | `signup_completed`, `event_registration_completed`, `competition_registration_completed`, `application_submitted`, `payment_completed` (extensible) |

All five events share one tracker, one receiver and one `conversions` table. They differ only by event key and by each campaign's commission rule.

## Data flow

```
 Partner ──share──▶ https://go.<domain>/r/<referral_code>
                         │
                         ▼  handle_redirect
          ┌──────────────────────────────────────────────┐
          │ rate-limit (per IP)                          │
          │ code → referral_links → partner, campaign    │  (never trusts browser IDs)
          │ campaign live? partner approved & active?    │
          │ destination host allow-listed?               │
          │ bot UA? → record, redirect, NO Click ID      │
          │ duplicate / flood signals                    │
          │ Click ID = CLK_<ms36>_<rand10>_<hmac10>      │
          │ INSERT click_events                          │
          └──────────────────────────────────────────────┘
                         │ 302 → <campaign destination>?tt_click_id=CLK_…
                         ▼
             trusttrack.js stores ID (localStorage + first-party cookie)
                         │ … user completes action …
                         ▼ TrustTrack.track(event, {dedupe_key})
             GET /pixel.gif?event&event_id&click_id&cids&ts&v&url[&value]
                         │
                         ▼  handle_pixel
          ┌──────────────────────────────────────────────┐
          │ rate-limit; log every request (pixel_events) │
          │ event type valid & active?                   │
          │ event_id present & well-formed?              │
          │ Click ID signature valid? (HMAC, no DB hit)  │
          │ click exists & status=valid?                 │
          │ within campaign attribution window?          │
          │ attribution model (first/last click)         │
          │ event_id already recorded → duplicate_event  │
          │ campaign has rule for event?                 │
          │ click+event already converted → dup + flag   │
          │ partner active?                              │
          │ BEGIN; lock campaign row; caps & budget      │
          │ commission = rule(partner, value)            │
          │ INSERT conversions (pending) + earnings      │
          │ fraud rules (+ advisory ML) → risk, flags,   │
          │ case if score ≥ hold                         │
          │ COMMIT  (unique constraints = idempotency)   │
          └──────────────────────────────────────────────┘
                         │
                         ▼
     Dashboards (polling, every N seconds) read persisted state only
```

## Identifiers

| ID | Format | Notes |
|---|---|---|
| Partner | `AFF_0001` | Display/reference only. Never an authentication credential. |
| Agency | `AGENCY_001` | |
| Admin | `ADMIN_001` | |
| Campaign | `CAMP_0001` | Admin can set it explicitly |
| Referral code | 10 chars from `[a-z2-9]` (≈ 50 bits) | One per partner × campaign × channel (`link`, `qr`) |
| Click ID | `CLK_<ms base36>_<10 random>_<10 HMAC>` | The HMAC with `CLICK_ID_SECRET` makes forged IDs fail cheaply. The ID carries **no** partner or campaign data. |
| Event ID | `EVT_<event>_<dedupe_key>` (tracker default) or a caller-supplied ID | Globally unique (`conversions.event_id` UNIQUE) |
| Conversion | `CONV_…` | |

## Idempotency and correctness guarantees

* `conversions.event_id` is **UNIQUE**, so the same event can never be recorded twice.
* `UNIQUE(click_event_id, event_type_id)` means at most one payable conversion per click per event type. Signup and event registration from one click are both allowed.
* `UNIQUE(conversion_id, kind)` on `earnings` prevents duplicate commission credits.
* Caps and budgets are checked under `SELECT … FOR UPDATE` on the campaign row.
* A concurrent duplicate that loses the race hits an `IntegrityError` and is logged as `duplicate_event`.
* Status transitions (`pending → approved → paid`, `→ rejected`, `→ reversed`) move the conversion and its ledger row in one transaction. Paid-then-reversed creates a negative `clawback` row that is netted against the next payout.
* Clicks never create earnings. Only conversion events with an active rule do.
* Conversions start as **pending**. They become payable only when approved, either by an admin or by optional auto-approval of low-risk conversions, which is off by default.

## Attribution rules

* **Window.** A per-campaign `attribution_window_days`, enforced on the server from the click timestamp. The browser keeps IDs for `attributionDays` (30 by default) to save storage.
* **Model.** The tracker keeps up to 5 Click IDs (append-only) and sends the latest as `click_id` plus the history as `cids`. The server takes the most recent valid, unexpired click to pick the campaign, then picks the first or latest click *for that campaign* according to `attribution_model`.
* **QR.** A QR code encodes a separate referral code (channel `qr`) for the same partner and campaign. Scans are tracked separately (`click_events.source = 'qr'`). Changing a campaign's destination re-points every link and QR code without reprinting, and the change is audit-logged.

## Storage and privacy

* IPs are never stored raw. `ip_hash` is a salted SHA-256, and `ip_prefix_hash` hashes the /24 or /48 network for concentration analysis. A browser "fingerprint" is only a salted hash of the user agent and accept-language.
* The page URL sent by the tracker is origin + path only, with no query string.
* A retention purge (Admin › Settings) removes user agents, hashes and referrers older than `data_retention_days`.
* Consent mode keeps Click IDs in memory until `setConsent(true)`.

## Fraud intelligence (admin-only)

1. **Real-time rules** run on every click and conversion. Examples include instant conversions, automated user agents, a browser changed since the click, IP and device clusters, click floods, bursts and repeated event attempts. Every rule adds explainable points.
2. **Single-signal cap.** If all signals come from one family, the score is capped at 55, which is below High.
3. **Batch analysis** (hourly cron, or on demand) looks at partner behaviour against peers using robust z-scores. It checks click volume, conversion rate, timing, bursts, network, device and geographic concentration, duplicate pixels, agency-member dominance, campaign-level spikes and invalid-code probing. An Isolation Forest runs over the partner feature matrix. A case opens only when two or more signal families agree.
4. **Advisory ML.** An XGBoost classifier plus an Isolation Forest are trained on **synthetic** data and registered with `validation_status = synthetic_only_not_validated`. The model adds at most +15 points, and only when a rule has already fired. Its explanations are XGBoost per-feature contributions.
5. **Cases** carry the score, level, signals with evidence, related Click and conversion IDs, a timeline, a recommended action, an uncertainty note, notes and actions. Every action is audit-logged.

Partners and agencies never receive risk scores, flags, cases or model output. The serializers for portal endpoints explicitly omit them, and an automated test checks this.

## Live updates

Dashboards poll persisted state through SWR with `refreshInterval`. The default is 10 seconds; live panels poll every 5 seconds. The admin `/api/admin/live` and partner `/api/portal/live` endpoints return the latest *committed* events only. A pixel that fails validation never shows as a conversion.

## Scaling notes

* The rate limiter is per process. With several instances, put a shared limiter (Redis or a CDN/WAF rule) in front of `/r/` and `/pixel.gif`.
* The redirect and pixel endpoints do a handful of indexed lookups. Hot indexes: `referral_links.code`, `click_events.click_id`, `conversions.event_id`, and `(partner_id, created_at)`.
* Batch analysis and ML training run outside the request path, through the cron job or a background thread.
