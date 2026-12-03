# TrustTrack API & Tracking Reference

Base URLs (all configured through environment variables):

| Purpose | Env var | Example |
|---|---|---|
| Referral redirects | `PUBLIC_REDIRECT_URL` | `https://go.yourdomain.com/r/<code>` |
| Tracker script and pixel | `PUBLIC_TRACKER_URL` | `https://tracker.yourdomain.com/v1/trusttrack.js`, `/pixel.gif` |
| Application API | Frontend proxy (`/api/*` → backend) | `https://trusttrack.yourdomain.com/api/...` |

Interactive OpenAPI docs are served at `/docs` on the backend when `ENVIRONMENT` is not `production`.

---

## 1. Public tracking endpoints (no auth)

### `GET /r/{code}`: referral redirect

* `302` to the campaign's stored destination with `tt_click_id=CLK_…` appended. Existing query parameters are preserved, and any `tt_click_id` already in the destination is replaced.
* The destination always comes from the database and must match `ALLOWED_DESTINATION_HOSTS`. It is never taken from the request.
* `404` HTML page for an unknown or disabled code. That attempt is logged as `invalid_code` and feeds the probing detector.
* `410` HTML page for draft or archived campaigns.
* Campaign paused or ended, partner not approved or suspended, a bot user agent, or a rate-limited client: the visitor is still redirected to the destination, but **without** a Click ID. The click is logged with that status.
* Headers: `Cache-Control: no-store`, `X-Robots-Tag: noindex`.

### `GET /pixel.gif`: conversion pixel

Always returns `200` and a 1×1 transparent GIF with `Cache-Control: no-store`, whatever the outcome. The outcome is recorded in `pixel_events`.

| Param | Required | Description |
|---|---|---|
| `event` | yes | Event key, `[a-z0-9_]{3,64}`, must exist and be active |
| `event_id` | yes | Idempotency key, `[A-Za-z0-9_\-:.]{6,128}` |
| `click_id` | yes* | Latest stored Click ID (HMAC-verified) |
| `cids` | no | Comma-separated Click ID history (≤ 6) for first-click models |
| `value` | no | Order value in INR (percentage rules). Treated as untrusted. |
| `ts`, `v`, `url` | no | Client timestamp, tracker version, page origin+path |
| `test` | no | `1` = installation test. Logged as `test_received`; never creates a conversion. |

\* Either `click_id` or `cids` must be present for attribution.

**Outcomes** (`pixel_events.status`):

| Status | Conversion created? | Meaning |
|---|---|---|
| `accepted` | yes (pending) | Attributed and recorded |
| `duplicate_event` | no | `event_id` already recorded (idempotent replay) |
| `duplicate_conversion` | no | Click already converted for this event type with another `event_id`. Fraud flag added. |
| `missing_click_id` | no | No Click ID: organic visitor, or storage was cleared |
| `invalid_click_id` | no | Bad signature, unknown ID, or the click was not valid (e.g. bot) |
| `expired` | no | Outside the campaign's attribution window |
| `invalid_event_type` | no | Unknown or inactive event |
| `not_configured` | no | The campaign has no active rule for this event |
| `missing_event_id` | no | No or malformed `event_id` |
| `ineligible_click` | no | Partner account no longer active |
| `cap_reached` | no | Campaign conversion limit or budget exhausted |
| `test_received` | no | Installation test |
| `rate_limited` | no | Too many requests from this IP (not logged, to protect the DB) |

### `GET /pixel.json`

Same processing as `/pixel.gif`. Returns `{"status", "detail", "conversion": bool}` with `Access-Control-Allow-Origin: *`. The tracker uses it in debug mode, and so does the installation tester. It never returns partner or campaign data.

### `POST|GET /postback` — server-to-server conversion postback

Called by Unstop's **backend** after a confirmed action. Auth: `X-TrustTrack-Key: ttpk_...` (or `Authorization: Bearer`,
or `?key=` for GET). Fields: `click_id`, `event`, `dedupe_key` (caller's record ID), optional `value`, `user_ip`, `user_agent`, `test`.
The event ID is `EVT_<event>_<dedupe_key>` — identical to what `trusttrack.js` builds — so pixel + postback for the same action count once.
Same pipeline and outcomes as `/pixel.gif`, returned as JSON with HTTP 200; 400 malformed, 401 bad key, 429 rate limited.
Fraud signals use only the student's `user_ip`/`user_agent` when supplied, never the calling server's.
Keys are managed in Admin › Tracking & Pixels (`GET/POST /api/admin/postback-keys`, `POST /api/admin/postback-keys/{id}/revoke`, Main Admin only); only a SHA-256 hash is stored.
Full integration guide: `docs/UNSTOP_SERVER_POSTBACK_GUIDE.md`.

### `GET /v1/trusttrack.js` · `GET /trusttrack.js`

The tracker script. `/v1/` has a 1-hour cache, `/trusttrack.js` a 5-minute cache. Responses include an `ETag` (SHA-256 prefix) and an `X-TrustTrack-Version` header.

### `GET /health`

Liveness, DB connectivity, last pixel time, tracker file presence and request/error counters. Returns `503` when degraded.

### `GET /demo/*` (only when `ENABLE_DEMO=true`)

Synthetic Unstop sandbox: `/demo`, `/demo/signup`, `/demo/event`, `/demo/competition`, `/demo/apply`, `/demo/pay`, `/demo/pixel-test`.

---

## 2. Authentication

* `POST /api/auth/login` sets an **httpOnly** session cookie, `tt_session` (JWT HS256, `SESSION_HOURS`, `SameSite=Lax`, `Secure` in production).
* Every state-changing request authenticated by cookie must send the header **`x-tt-csrf: 1`**. A cross-site form or image cannot set it.
* API clients may instead send `Authorization: Bearer <token>`.
* Roles: `super_admin` (Main Admin), `mini_admin`, `partner`, `agency`, `agency_member`. Authorization is enforced in `backend/app/deps.py` on every endpoint. Suspension or rejection bumps `token_version`, which revokes sessions immediately.
* Partner-facing endpoints return `404` (not `403`) for resources the caller may not see, so they don't leak whether a resource exists.

Errors use `{"detail": "..."}` with standard status codes: 401 unauthenticated, 403 forbidden, 404 not found, 409 conflict or invalid state transition, 422 validation, 429 rate limited.

---

## 3. Endpoint index

Generated from the application's OpenAPI schema.

| Method | Path | Handler |
|---|---|---|
| `GET` | `/` | Root |
| `GET` | `/api/admin/agencies` | List Agencies |
| `GET` | `/api/admin/agencies/{aid}` | Agency Detail |
| `POST` | `/api/admin/agencies/{aid}/status` | Agency Status |
| `GET` | `/api/admin/applications` | List Applications |
| `POST` | `/api/admin/applications/{app_id}/decision` | Decide Application |
| `GET` | `/api/admin/audit-logs` | Audit Logs |
| `GET` | `/api/admin/campaigns` | List Campaigns |
| `POST` | `/api/admin/campaigns` | Create Campaign |
| `GET` | `/api/admin/campaigns/{cid}` | Get Campaign |
| `PUT` | `/api/admin/campaigns/{cid}` | Update Campaign |
| `DELETE` | `/api/admin/campaigns/{cid}` | Delete Campaign |
| `POST` | `/api/admin/campaigns/{cid}/assignments` | Assign |
| `DELETE` | `/api/admin/campaigns/{cid}/assignments/{pid}` | Unassign |
| `POST` | `/api/admin/campaigns/{cid}/status` | Set Status |
| `GET` | `/api/admin/clicks` | Clicks |
| `GET` | `/api/admin/conversions` | Conversions |
| `POST` | `/api/admin/conversions/bulk` | Conversion Bulk |
| `GET` | `/api/admin/conversions/{conv_id}` | Conversion Detail |
| `POST` | `/api/admin/conversions/{conv_id}/status` | Conversion Status |
| `GET` | `/api/admin/event-types` | List Event Types |
| `POST` | `/api/admin/event-types` | Create Event Type |
| `PUT` | `/api/admin/event-types/{eid}` | Update Event Type |
| `GET` | `/api/admin/fraud/cases` | Fraud Cases |
| `GET` | `/api/admin/fraud/cases/{case_id}` | Fraud Case |
| `POST` | `/api/admin/fraud/cases/{case_id}/action` | Case Action |
| `POST` | `/api/admin/fraud/cases/{case_id}/notes` | Case Note |
| `GET` | `/api/admin/fraud/models` | Models |
| `POST` | `/api/admin/fraud/models/deactivate` | Deactivate Models |
| `POST` | `/api/admin/fraud/models/train` | Train Model |
| `POST` | `/api/admin/fraud/models/{mid}/activate` | Activate Model |
| `GET` | `/api/admin/fraud/overview` | Fraud Overview |
| `POST` | `/api/admin/fraud/run-analysis` | Run Analysis |
| `GET` | `/api/admin/impersonation-sessions` | Impersonation Sessions |
| `GET` | `/api/admin/live` | Live |
| `GET` | `/api/admin/overview` | Overview |
| `GET` | `/api/admin/partners` | Directory |
| `GET` | `/api/admin/partners/export.csv` | Export |
| `GET` | `/api/admin/partners/{pid}` | Profile |
| `PUT` | `/api/admin/partners/{pid}` | Edit |
| `POST` | `/api/admin/partners/{pid}/assignments` | Assign |
| `DELETE` | `/api/admin/partners/{pid}/assignments/{cid}` | Unassign |
| `POST` | `/api/admin/partners/{pid}/email-change` | Request Email Change |
| `POST` | `/api/admin/partners/{pid}/impersonate` | Start Impersonation |
| `POST` | `/api/admin/partners/{pid}/notes` | Add Note |
| `GET` | `/api/admin/partners/{pid}/payout-details` | Reveal Payout |
| `GET` | `/api/admin/partners/{pid}/removal-preview` | Removal Preview |
| `POST` | `/api/admin/partners/{pid}/send-verification` | Send Verification |
| `POST` | `/api/admin/partners/{pid}/status` | Change Status |
| `POST` | `/api/admin/partners/{pid}/verify-phone` | Verify Phone |
| `GET` | `/api/admin/payouts` | List Payouts |
| `POST` | `/api/admin/payouts/batches` | Create Batch |
| `GET` | `/api/admin/payouts/summary` | Payout Summary |
| `POST` | `/api/admin/payouts/{pid}/action` | Payout Action |
| `GET` | `/api/admin/reports/{kind}.{fmt}` | Export Report |
| `GET` | `/api/admin/settings` | Get Settings Api |
| `PUT` | `/api/admin/settings` | Put Settings |
| `POST` | `/api/admin/settings/purge` | Purge Old Data |
| `GET` | `/api/admin/team` | List Team |
| `POST` | `/api/admin/team` | Create |
| `PUT` | `/api/admin/team/{uid}` | Update |
| `POST` | `/api/admin/team/{uid}/status` | Set Status |
| `GET` | `/api/admin/tracking` | Tracking Overview |
| `GET` | `/api/admin/tracking/pixel-events` | Pixel Events |
| `GET` | `/api/admin/users` | List Users |
| `POST` | `/api/auth/forgot-password` | Forgot |
| `POST` | `/api/auth/login` | Login |
| `POST` | `/api/auth/logout` | Logout |
| `POST` | `/api/auth/logout-all` | Logout All |
| `GET` | `/api/auth/me` | Me |
| `POST` | `/api/auth/register` | Register |
| `POST` | `/api/auth/reset-password` | Reset |
| `POST` | `/api/auth/verify-email` | Verify Email |
| `POST` | `/api/impersonation/end` | Stop Impersonation |
| `GET` | `/api/portal/agency/members` | Members |
| `POST` | `/api/portal/agency/members` | Invite Member |
| `DELETE` | `/api/portal/agency/members/{mid}` | Remove Member |
| `POST` | `/api/portal/agency/members/{mid}/campaigns` | Assign Member |
| `DELETE` | `/api/portal/agency/members/{mid}/campaigns/{cid}` | Unassign Member |
| `GET` | `/api/portal/applications` | My Applications |
| `POST` | `/api/portal/applications/{app_id}/withdraw` | Withdraw |
| `GET` | `/api/portal/campaigns/{cid}` | Campaign Detail |
| `POST` | `/api/portal/campaigns/{cid}/apply` | Apply |
| `POST` | `/api/portal/campaigns/{cid}/invitation` | Invitation |
| `POST` | `/api/portal/campaigns/{cid}/links` | Generate Links |
| `GET` | `/api/portal/conversions` | My Conversions |
| `GET` | `/api/portal/earnings` | Earnings |
| `GET` | `/api/portal/links` | My Links |
| `GET` | `/api/portal/links/{link_id}/qr.{fmt}` | Qr |
| `POST` | `/api/portal/links/{link_id}/regenerate` | Regenerate Link |
| `GET` | `/api/portal/live` | Live |
| `GET` | `/api/portal/marketplace` | Marketplace |
| `GET` | `/api/portal/my-campaigns` | My Campaigns |
| `GET` | `/api/portal/overview` | Overview |
| `GET` | `/api/portal/payouts` | Payouts |
| `GET` | `/api/portal/performance` | Performance |
| `GET` | `/api/portal/profile` | Profile |
| `PUT` | `/api/portal/profile` | Update Profile |
| `GET` | `/health` | Health |
| `GET` | `/pixel.gif` | Pixel |
| `GET` | `/pixel.json` | Pixel Json |
| `GET` | `/r/{code}` | Referral Redirect |
| `GET` | `/trusttrack.js` | Tracker Latest |
| `GET` | `/v1/trusttrack.js` | Tracker V1 |

### Notable request bodies

**Create campaign:** `POST /api/admin/campaigns`

```json
{
  "name": "Unstop Hackathon 2027", "campaign_code": "CAMP_0001",
  "destination_url": "https://unstop.com/hackathons/<UNSTOP_PATH>",
  "status": "active", "visibility": "public | private | invite_only | direct",
  "start_at": "2027-01-01T00:00:00Z", "end_at": "2027-03-01T00:00:00Z",
  "attribution_window_days": 30, "attribution_model": "last_click | first_click",
  "max_budget": 500000, "max_conversions": null,
  "eligibility": {"partner_types": ["student_ambassador"]},
  "rules": [
    {"event_type": "signup_completed", "commission_type": "fixed", "amount": 5},
    {"event_type": "event_registration_completed", "commission_type": "fixed", "amount": 15},
    {"event_type": "application_submitted", "commission_type": "fixed", "amount": 25},
    {"event_type": "payment_completed", "commission_type": "percentage", "percentage": 10, "max_commission": 100},
    {"event_type": "competition_registration_completed", "commission_type": "tiered", "amount": 12,
     "tiers": [{"min_conversions": 0, "amount": 12}, {"min_conversions": 51, "amount": 15}]}
  ]
}
```

A tier applies from the Nth conversion of that event by the partner. For example, `min_conversions: 51` pays from the 51st.

**Assign partners:** `POST /api/admin/campaigns/{id}/assignments`, body `{"partner_ids": [1,2], "mode": "direct | invite | private"}`.
`direct` grants immediate promotion rights, `invite` waits for the partner to accept, and `private` makes the campaign visible so the partner can apply.

**Conversion review:** `POST /api/admin/conversions/{id}/status` with `{"status": "approved | rejected | reversed", "reason": "..."}`.
Allowed transitions: pending→approved/rejected, approved→rejected/reversed, rejected→approved, paid→reversed (books a clawback).

**Payouts:** `POST /api/admin/payouts/batches` with `{"partner_ids": null}` batches everyone with an approved, unbatched balance ≥ `min_amount`. Then call `POST /api/admin/payouts/{id}/action` with `{"action": "mark_paid", "reference": "UTR…"}` or `{"action": "mark_failed"}`. A failed payout returns its balance.

**Fraud case action:** `POST /api/admin/fraud/cases/{id}/action` with `{"action": "investigate | mark_legitimate | confirm_fraud | close | reject_conversions | approve_conversions | suspend_partner", "note": "..."}`.

**Reports:** `GET /api/admin/reports/{conversions|clicks|partners|payouts}.{csv|xlsx}`. Accepts the same filters as the dashboards: `date_from`, `date_to`, `campaign_id`, `partner_id`, `agency_id`, `event_type`, `status`, `include_synthetic`. Cells starting with `= + - @` are escaped to prevent formula injection.

---

## 4. Data model (PostgreSQL)

`users`, `partners` (one row per promoting account: individual, agency owner or agency member), `agencies`, `agency_members`, `campaigns`, `commission_rules`, `campaign_assignments`, `campaign_applications`, `referral_links`, `click_events`, `pixel_events`, `conversions`, `conversion_event_types`, `earnings` (ledger), `payouts`, `payout_batches`, `fraud_flags`, `fraud_cases`, `fraud_case_notes`, `fraud_models` (registry, including the serialized model), `fraud_model_scores`, `admin_audit_logs`, `tracking_settings`, `tracker_versions`.

Migrations: `backend/alembic/versions`. Synthetic rows carry `is_synthetic = true`. Their `synthetic_label` names the generator pattern and is **not** a confirmed fraud label.


---

## 5. Partner management, Mini Admins and impersonation

**Permissions.** The Main Admin holds everything. A Mini Admin holds only the permissions granted in `admin_permissions`, applied to partners in their scope: all partners (`scope_all`), or partners assigned to or applying for a campaign in `campaign_scope`. Out-of-scope partners return `404`. Everything outside `/api/admin/partners*` stays Main-Admin only.

| Permission | Gates |
|---|---|
| `partners.view_directory` | `GET /api/admin/partners` |
| `partners.view_profile` | `GET /api/admin/partners/{id}` (audited as `partner.profile_viewed`) |
| `partners.view_personal` / `view_education` / `view_campaigns` / `view_referrals` / `view_financial` | Profile sections and directory columns (masked or omitted without them) |
| `partners.edit` | Edit, notes, email-change and verification workflows |
| `partners.approve` · `suspend` · `reactivate` · `remove` · `restore` | `POST /{id}/status` actions |
| `partners.assign_campaigns` · `unassign_campaigns` | `POST/DELETE /{id}/assignments` (in-scope campaigns only; `?restrict=true` blocks the campaign) |
| `partners.export` | `GET /api/admin/partners/export.csv` |
| `partners.impersonate_view` · `impersonate_manage` | `POST /{id}/impersonate` with `mode` |

Revealing unmasked payout details (`GET /{id}/payout-details`) is Main Admin only and always audited.

**Edit.** `PUT /api/admin/partners/{id}` with the changed fields and a required `reason`. The audit event stores `{field: {from, to}}`. There is no password or credential field. Changing the email goes through `POST /{id}/email-change`, and the address only changes after the owner of the new inbox calls `POST /api/auth/verify-email`.

**Status.** `POST /api/admin/partners/{id}/status` with `{"action", "reason", "confirm_partner_code"}`.
Removal is soft: login is blocked, sessions are revoked, campaign access is withdrawn, and conversions, earnings, payouts, clicks and audit history are all kept. Restore and reactivate re-check campaign eligibility and never re-grant access that was withdrawn.

**Impersonation.** `POST /api/admin/partners/{id}/impersonate` with `{"reason", "mode": "view|manage"}` creates an `impersonation_sessions` row (admin, partner, mode, reason, start, expiry, end). It also sets the short-lived httpOnly cookie `tt_imp` next to the admin's own session.
* Every request re-validates the session row, its expiry, the admin's current session and token version, the permission and scope, and that the target is still active. Failure ends the session and falls back to the admin identity.
* Requests are evaluated as the partner, so every admin endpoint returns 403 while impersonating. Nested impersonation is impossible.
* View mode rejects every state-changing request. Manage mode allows only profile updates (no payout fields), link generation and regeneration, applications and invitations. Sensitive ones return `428` until resent with `x-tt-confirm: 1`.
* Each state-changing request is logged as `impersonation.action` with the admin as actor, plus `impersonation.started` and `impersonation.ended`.
* `POST /api/impersonation/end` ends the session and returns the admin to the partner's profile. Logging out also ends it.
