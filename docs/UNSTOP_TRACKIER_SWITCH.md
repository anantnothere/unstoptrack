# Switching Unstop's backend from Trackier to TrustTrack

TrustTrack accepts the same server-to-server postback that `App\Services\TrackierService` already sends to
Trackier (`{TRACKIER_BASE_URL}/acquisition`). No PHP code has to change.

## 1. Change two settings in the backend `.env`

```env
TRACKIER_BASE_URL=https://trusttrack-api.onrender.com
TRACKIER_SECURITY_TOKEN=ttpk_...        # postback key from TrustTrack Admin › Tracking & Pixels
```

Use the address shown in TrustTrack Admin › Tracking & Pixels › Status & logs › "Switching from Trackier"
(it changes if a custom domain such as `track.unstop.com` is set up). Then clear the config cache:

```bash
php artisan config:clear
```

## 2. What TrustTrack does with each parameter

| Trackier parameter | TrustTrack |
|---|---|
| `security_token` | Must be a TrustTrack postback key (`ttpk_…`). Header `X-TrustTrack-Key` also works. |
| `click_id` | TrustTrack click ID (`CLK_…`) the student arrived with. See step 3. |
| `goal_value` | Mapped to a TrustTrack event in Admin › Tracking & Pixels › Trackier goals. A TrustTrack event name such as `competition_registration_completed` works without mapping. A goal that is not mapped yet is held (`"status": "pending_goal_mapping"`) and counted as soon as the admin maps it, so nothing is lost. |
| `txn_id` | De-duplication key. The same `txn_id` is counted once, so retries are safe. Strongly recommended. |
| `sale_amount` / `revenue` | Amount in INR, used for percentage commissions. |
| `currency`, `campaign_id`, `sub1`–`sub10` | Accepted and ignored. The click already identifies the campaign and partner. |
| `user_ip`, `user_agent` (optional, new) | The student's IP and browser, which improve fraud checks. |

GET, POST form and POST JSON are all accepted.

## 3. The click ID

TrustTrack partner links send students to the campaign page with `?tt_click_id=CLK_...`, and the
TrustTrack tracker script stores it in the `_tt_attr` cookie on `.unstop.com`.

If Unstop's site already captures Trackier's click ID from a URL parameter (for example `click_id`), keep
that code. The TrustTrack admin enters that parameter name once (Admin › Tracking & Pixels › "Also put the
click ID in this link parameter") and every partner link then also carries `?click_id=CLK_...`.
A single campaign can instead use the macro in its destination URL, as in Trackier:

```
https://unstop.com/competitions/some-hackathon?click_id={click_id}
```

TrustTrack replaces `{click_id}` with its own click ID on every redirect. If the backend validates the
format of a click ID (Trackier IDs are 24 hex characters), allow TrustTrack IDs too: they match
`^CLK_[0-9a-z]+_[a-z2-9]{10}_[a-z2-7]{10}$`.

## 4. Responses

HTTP 200 with JSON for every processed request:

```json
{"success": true, "status": "accepted", "message": "accepted", "conversion": "CONV_...", "event": "competition_registration_completed"}
```

`success` is `true` for `accepted`, `duplicate_event` and `test_received`. Other statuses (`expired`,
`invalid_click_id`, `invalid_event_type`, `not_configured`, `cap_reached`, …) are listed in
`UNSTOP_SERVER_POSTBACK_GUIDE.md`. Only a wrong or missing key (401), a malformed body (400) or too many
requests (429) use other codes. Retry only on network errors or 5xx.

## 5. Test before switching

```bash
curl "https://trusttrack-api.onrender.com/acquisition?security_token=ttpk_...&goal_value=competition_registration_completed&test=1"
# {"success": true, "status": "test_received", ...}
```

To run both systems for a while, call `TrackierService` twice, once per base URL and token. TrustTrack's
`txn_id` de-duplication keeps retries and the browser pixel from double counting.
