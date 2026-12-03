# TrustTrack — Server-to-Server Postback Guide (for Unstop developers)

Use this when Unstop's **backend** should report conversions (registrations, signups, payments)
to TrustTrack directly, instead of — or in addition to — the browser pixel.

| | |
|---|---|
| **Endpoint** | `POST https://trusttrack-api.onrender.com/postback` *(will change if a custom domain is set up — use the value shown in TrustTrack Admin › Tracking & Pixels)* |
| **Auth** | Header `X-TrustTrack-Key: ttpk_…` (key given to you privately by the TrustTrack admin) |
| **Body** | JSON: `click_id`, `event`, `dedupe_key`, optional `value`, `user_ip`, `user_agent` |
| **When** | Right after your database has committed a successful action |

---

## 0. First: fix the current GTM setup

The GTM tag that fires a conversion **when a URL containing the click ID opens** must be removed.
It reports every *visit* as a *registration*.

* **Keep** the TrustTrack tracker tag (`/v1/trusttrack.js`) on **All Pages** — it is needed (it captures and stores the click ID, see step 1).
* **Remove** the trigger/tag that calls `TrustTrack.track(...)` on page load.

---

## 1. Get the click ID on your server

A student arrives from a partner link with `?tt_click_id=CLK_...` in the URL. Your server needs that
value at the moment the student registers. Two ways — pick one.

### Option A (recommended, almost no work): read the TrustTrack cookie

Because the tracker runs on every page (your GTM tag), it already saves the click ID in a first-party
cookie on `.unstop.com`:

```
Cookie name:  _tt_attr
Value (URL-encoded): CLK_mx4a..._9x~1764660000000|CLK_mx4b..._k2~1764663600000
                     └── click id ──┘ └ timestamp ms ┘   (oldest first, newest last, max 5)
```

Your registration request from the browser carries this cookie automatically. Read it, URL-decode it,
and take the **last** click ID:

```js
// Node.js / Express
function trustTrackClickId(req) {
  const raw = req.cookies?._tt_attr;               // with cookie-parser
  if (!raw) return null;
  const entries = decodeURIComponent(raw).split("|").filter(Boolean);
  const last = entries[entries.length - 1];
  return last ? last.split("~")[0] : null;          // "CLK_..."
}
```

```python
# Python (Django: request.COOKIES / Flask: request.cookies / FastAPI: request.cookies)
from urllib.parse import unquote

def trusttrack_click_id(cookies) -> str | None:
    raw = cookies.get("_tt_attr")
    if not raw:
        return None
    entries = [e for e in unquote(raw).split("|") if e]
    return entries[-1].split("~")[0] if entries else None
```

> The cookie is set with `cookieDomain: ".unstop.com"` (from the tracker config), so it reaches every
> Unstop subdomain, including your API domain if it is a subdomain of unstop.com. If your API is on a
> different domain, use Option B or send the value from the browser with the registration request
> (`TrustTrack.getClickId()`).

### Option B: capture `tt_click_id` yourself

On any incoming page request, if the query string contains `tt_click_id`, store it (session, or your own
cookie for 30 days), then attach it to the user/registration. Keep only values matching
`^CLK_[0-9a-z]+_[a-z2-9]{10}_[a-z2-7]{10}$`. If a student arrives twice through different links, keep
the **latest**.

**No click ID?** The student was not referred by a partner. Simply don't call the postback
(calling it is harmless — it returns `missing_click_id`).

---

## 2. Send the postback after a successful action

Call it **after** the registration (or signup/payment) is committed in your database — never on
form submit and never for failed attempts.

```bash
curl -X POST https://trusttrack-api.onrender.com/postback \
  -H "X-TrustTrack-Key: $TRUSTTRACK_POSTBACK_KEY" \
  -H "Content-Type: application/json" \
  -d '{
        "click_id":   "CLK_mx4abcd1_abcdefghjk_abcdefghij",
        "event":      "competition_registration_completed",
        "dedupe_key": "REG-98765",
        "user_ip":    "49.36.12.7",
        "user_agent": "Mozilla/5.0 (Linux; Android 14) ..."
      }'
```

### Fields

| Field | Required | Description |
|---|---|---|
| `click_id` | yes | From step 1 |
| `event` | yes | One of: `signup_completed`, `event_registration_completed`, `competition_registration_completed`, `application_submitted`, `payment_completed` (only events the campaign pays for are accepted) |
| `dedupe_key` | yes | **Your own ID for this action** — user ID for signup, registration ID, application ID, order ID. Sending the same one again is always counted once, so retries are safe. |
| `value` | payments only | Amount in INR, e.g. `499` — used for percentage commissions |
| `user_ip` | recommended | The **student's** IP address (from their registration request), not your server's |
| `user_agent` | recommended | The **student's** browser `User-Agent` header from their registration request |
| `test` | no | `true` = connectivity test: verifies key + format, creates nothing |

`user_ip` / `user_agent` are optional but improve fraud detection (e.g. detecting bots or many
registrations from one device). Without them, TrustTrack simply skips device/network checks — it does
**not** treat your server's IP as the student's.

### Authentication

Preferred: header `X-TrustTrack-Key: ttpk_...`. Also accepted: `Authorization: Bearer ttpk_...`.
For GET requests, `?key=ttpk_...` works but puts the key into URLs/logs — avoid it.

**Keep the key server-side only** (environment variable / secret manager). Never put it in website or
app code. If it leaks, the TrustTrack admin revokes it in one click and issues a new one.

### Accepted formats

`POST` with JSON (preferred) or form-encoded body, or `GET` with query parameters.

---

## 3. Responses

| HTTP | `status` | Meaning / what to do |
|---|---|---|
| 200 | `accepted` | ✅ Conversion recorded (`conversion` contains its reference) |
| 200 | `duplicate_event` | Already recorded (retry, or also sent by the browser pixel). Do nothing. |
| 200 | `duplicate_conversion` | This click already converted for this event with a **different** `dedupe_key`. Check you send a stable ID. |
| 200 | `missing_click_id` | No click ID sent — student wasn't referred. Fine. |
| 200 | `invalid_click_id` | Click ID altered, truncated, unknown, or from a bot. |
| 200 | `expired` | Outside the campaign's attribution window (default 30 days). |
| 200 | `not_configured` | The campaign doesn't pay for this event. |
| 200 | `invalid_event_type` | Unknown event name. |
| 200 | `ineligible_click` | The partner's account is no longer active. |
| 200 | `cap_reached` | Campaign limit/budget reached. |
| 200 | `test_received` | Test call OK. |
| 400 | `missing_dedupe_key` / `bad_request` | Fix the request. |
| 401 | `unauthorized` | Missing, wrong or revoked key. |
| 429 | `rate_limited` | Slow down (limit: 6,000/min per key). |
| 5xx / network error | — | Retry later. |

Example success:

```json
{"status": "accepted", "detail": null, "conversion": "CONV_MX7AB12CD", "event_id": "EVT_competition_registration_completed_REG-98765"}
```

### Retries & timeouts

* Send the postback **asynchronously** (queue/background job) so registration never waits on it.
* Timeout ~5 s. Retry **only** on network errors, 429 and 5xx — e.g. after 1 min, 5 min, 30 min, 2 h.
  Retrying is safe: the same `dedupe_key` is never counted twice.
* Don't retry 200/400/401 responses.
* On the **free hosting plan** the server can take ~50 s to wake up after being idle; use a generous
  timeout or rely on retries until TrustTrack is on a paid plan.

---

## 4. Code examples

### Node.js

```js
async function sendTrustTrackPostback({ clickId, event, dedupeKey, value, userIp, userAgent }) {
  if (!clickId) return;                                   // not a referred student
  const res = await fetch("https://trusttrack-api.onrender.com/postback", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-TrustTrack-Key": process.env.TRUSTTRACK_POSTBACK_KEY },
    body: JSON.stringify({ click_id: clickId, event, dedupe_key: String(dedupeKey), value,
                           user_ip: userIp, user_agent: userAgent }),
    signal: AbortSignal.timeout(5000),
  });
  if (res.status >= 500 || res.status === 429) throw new Error("retry later");
  return res.json();                                      // { status: "accepted", ... }
}

// after the quiz registration is saved:
await queue.add(() => sendTrustTrackPostback({
  clickId: trustTrackClickId(req),
  event: "competition_registration_completed",
  dedupeKey: registration.id,
  userIp: req.ip,
  userAgent: req.get("user-agent"),
}));
```

### Python

```python
import os, requests

def send_trusttrack_postback(click_id, event, dedupe_key, value=None, user_ip=None, user_agent=None):
    if not click_id:
        return None                      # not a referred student
    r = requests.post(
        "https://trusttrack-api.onrender.com/postback",
        headers={"X-TrustTrack-Key": os.environ["TRUSTTRACK_POSTBACK_KEY"]},
        json={"click_id": click_id, "event": event, "dedupe_key": str(dedupe_key), "value": value,
              "user_ip": user_ip, "user_agent": user_agent},
        timeout=5,
    )
    if r.status_code >= 500 or r.status_code == 429:
        raise RuntimeError("retry later")
    return r.json()
```

---

## 5. Testing checklist

1. **Connectivity:** send `{"event": "competition_registration_completed", "test": true}` with your key →
   `{"status": "test_received"}`. It appears in TrustTrack Admin › Tracking & Pixels with a **server** badge.
2. **Real flow on staging:** the TrustTrack admin creates a test campaign whose destination is your
   staging page, and gives you a partner test link. Open it in an incognito window, register, and check
   your logs show `"status": "accepted"`. The conversion appears in TrustTrack under the right partner.
3. **Duplicates:** send the same postback again → `duplicate_event`; TrustTrack still shows one conversion.
4. **Organic user:** register without using a partner link → no postback (or `missing_click_id`).

## 6. Using pixel and postback together

You can run both. A registration sent by the browser (`TrustTrack.track(event, { dedupe_key: X })`)
and by your server (`dedupe_key: X`) produces the same internal event ID, so it is counted **once**.
The postback then acts as a backup when ad-blockers stop the browser pixel.

## 7. Questions to settle

* Which events you will send (for the quiz campaign: `competition_registration_completed`).
* Registrations made in the **Unstop mobile app**: the app must pass the click ID (from the link that
  opened it) to your backend for these to be attributed.
* Which environment variable / secret manager will hold `TRUSTTRACK_POSTBACK_KEY`.
