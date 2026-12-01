# Unstop × TrustTrack — Technical Pixel Integration Guide

**Audience:** Unstop engineering. **Integration type:** browser JavaScript + image pixel. No server-to-server integration is required.

**Effort:** one script tag on every page, plus one `TrustTrack.track()` call at each of up to five success points.

> Placeholders look like `<UNSTOP_…>`. TrustTrack does not know Unstop's internal URLs, components or API shapes. Your team maps each event below to the place in your code where the business action is *confirmed successful*.

Replace `https://tracker.yourdomain.com` with the production tracker domain from **Admin › Tracking & Pixels**, which always shows the exact live values.

---

## 0. How it works

```
Partner shares  https://go.yourdomain.com/r/<code>
        │  TrustTrack resolves the code server-side, records the click, issues a signed Click ID
        ▼
302 →  https://unstop.com/<campaign page>?tt_click_id=CLK_…
        │  trusttrack.js (on every Unstop page) stores the Click ID in first-party storage
        ▼
User signs up / registers / applies / pays  (may span many pages and days)
        │  Unstop's success handler calls  TrustTrack.track("<event>", { dedupe_key })
        ▼
GET https://tracker.yourdomain.com/pixel.gif?event=…&event_id=…&click_id=CLK_…
        │  TrustTrack validates, de-duplicates, attributes to partner + campaign,
        ▼  calculates commission (pending), runs fraud scoring
Partner and admin dashboards update
```

Your page never sends partner or campaign IDs. Everything is resolved on the server from the signed Click ID. The script contains no secrets.

---

## 1. Install the global tracker (every page)

Add the snippet once, in the shared layout or `<head>` template, so it runs on **every** Unstop page, including landing pages, auth pages and dashboards:

```html
<!-- TrustTrack: install once on every page, before </head> -->
<script>
  window.TrustTrackConfig = {
    endpoint: "https://tracker.yourdomain.com",
    cookieDomain: ".unstop.com",   // share attribution across Unstop subdomains
    debug: false
  };
  window.TrustTrack = window.TrustTrack || { q: [], track: function () { this.q.push(arguments); } };
</script>
<script src="https://tracker.yourdomain.com/v1/trusttrack.js" async></script>
```

* The 2-line stub means `TrustTrack.track()` is safe to call before the async script has loaded. Calls are queued and replayed.
* `/v1/trusttrack.js` is the stable major version. Non-breaking fixes ship there automatically with a 1-hour cache. `/trusttrack.js` is "latest" with a 5-minute cache.
* For single-page apps, load it once in the app shell. Route changes need no extra calls.

**Content Security Policy.** If Unstop uses CSP, allow:

```
script-src  https://tracker.yourdomain.com;
img-src     https://tracker.yourdomain.com;
connect-src https://tracker.yourdomain.com;   # only needed for debug mode (pixel.json)
```

### Optional configuration

| Option | Default | Meaning |
|---|---|---|
| `endpoint` | origin of the script | Tracker domain that receives pixels |
| `cookieDomain` | *(host-only)* | e.g. `.unstop.com` to share attribution across `unstop.com`, `www.unstop.com` and other subdomains |
| `attributionDays` | `30` | Browser-side retention of Click IDs. The server enforces each campaign's own window. |
| `requireConsent` | `false` | If `true`, Click IDs stay in memory until `TrustTrack.setConsent(true)` |
| `cleanUrl` | `true` | Removes `tt_click_id` from the address bar after capture |
| `sendWithoutClickId` | `true` | Sends events for organic visitors too. They are logged as `missing_click_id`, which is useful for checking coverage, and never create conversions. |
| `debug` | `false` | Console logging plus server status per event. Also enabled by adding `?tt_debug=1` to any URL. |

---

## 2. How the Click ID is captured

On every page load, the tracker reads `tt_click_id` from the URL:

1. It validates the format (`CLK_<time>_<random>_<signature>`). Malformed values are ignored.
2. It stores the ID in `localStorage` (`tt_attr`) and mirrors it to a first-party cookie (`_tt_attr`, `SameSite=Lax`, `Secure` on HTTPS). The cookie uses `cookieDomain` when it's set.
3. It removes `tt_click_id` from the URL with `history.replaceState`, keeping your other parameters.

Signature verification happens on the server. The browser only checks the format.

## 3. How the Click ID survives the registration journey

* It persists across pages, tabs, logins and returning visits for up to `attributionDays`.
* **New clicks are appended, never overwritten.** Up to 5 recent Click IDs are kept. The pixel sends the latest as `click_id` and the history as `cids`. The server then applies each campaign's model (last click or first click). Nothing on Unstop's side needs to know about campaigns.
* If `localStorage` is unavailable (private mode, blocked storage), the cookie copy is used. If both are unavailable, the ID lives in memory for the current page only.

**Cross-domain limitation (important).** Browser storage is per site. If any step of the journey runs on a **different registrable domain**, for example a payment page on a third-party domain or an auth flow on another domain, the Click ID is not readable there. In that case:

* fire the event back on an `unstop.com` page after the user returns, **or**
* carry `tt_click_id` through the redirect yourself and make sure the global tracker is installed on the receiving page.

Subdomains of `unstop.com` work when `cookieDomain: ".unstop.com"` is set. Unrelated domains never share storage automatically.

---

## 4–8. Fire events on the success state

Call `TrustTrack.track()` **only after Unstop's application has confirmed that the action succeeded**. For example, call it in the resolved promise of the API call, or on a confirmation view that is rendered only after success. Do **not** fire it just because a URL like `/success` was opened, since that can be refreshed, bookmarked or shared.

Always pass a stable `dedupe_key`: Unstop's own record ID for that action, such as a user ID, registration ID, application ID or order ID. It becomes the `event_id`, so retries, reloads and double submits are de-duplicated in the browser **and** on the server.

### 4. Signup → `signup_completed`

```js
// <UNSTOP_SIGNUP_SUCCESS_HANDLER>: account creation API call returned success
TrustTrack.track("signup_completed", { dedupe_key: <UNSTOP_NEW_USER_ID> });
```

Place it in the success callback that runs once the new account exists. This includes social and OAuth signups, after the account is actually created.

### 5. Event registration → `event_registration_completed`

```js
// <UNSTOP_EVENT_REGISTRATION_SUCCESS>
TrustTrack.track("event_registration_completed", { dedupe_key: <UNSTOP_REGISTRATION_ID> });
```

### 6. Competition registration → `competition_registration_completed`

```js
// <UNSTOP_COMPETITION_REGISTRATION_SUCCESS>  (solo or team; fire for the registering user)
TrustTrack.track("competition_registration_completed", { dedupe_key: <UNSTOP_COMPETITION_REGISTRATION_ID> });
```

### 7. Application submission → `application_submitted`

```js
// <UNSTOP_APPLICATION_SUBMIT_SUCCESS>
TrustTrack.track("application_submitted", { dedupe_key: <UNSTOP_APPLICATION_ID> });
```

### 8. Payment completion → `payment_completed`

```js
// <UNSTOP_PAYMENT_VERIFIED>: after Unstop has verified the gateway confirmation
TrustTrack.track("payment_completed", { dedupe_key: <UNSTOP_ORDER_ID>, value: <AMOUNT_IN_INR> });
```

`value` drives percentage commissions. A browser-supplied value can be tampered with, so conversions always start as **pending** and admins review them before payout. Fire this event only after server-side verification of the payment, not on the gateway redirect alone.

Ready-to-adapt examples: `tracking/pixels/signup.html`, `event-registration.html`, `competition-registration.html`, `application.html` and `payment.html`. All five use the same global tracker.

> **Why not a plain `<img>` pixel?** A static `<img src=".../pixel.gif">` cannot read the Click ID from browser storage. `TrustTrack.track()` reads it and loads the image pixel for you, with correct URL encoding.

### Return value

`TrustTrack.track()` returns a Promise that resolves to `{ status }`:

| Status | Meaning |
|---|---|
| `sent` | The pixel request completed (production mode) |
| `accepted`, `duplicate_event`, … | The server outcome (debug mode only, see §10) |
| `skipped_duplicate` | Already sent from this browser for this `event_id` |
| `queued` | Network failure after 3 attempts. It is retried on the next page load. |
| `invalid_event` | Event name is not `[a-z0-9_]{3,64}` |

Never block your UI on this Promise.

---

## 9. Testing each event

**Installation check (no conversions created).** Open any page with the tracker and run:

```js
TrustTrack.debug(true);
await TrustTrack.test("signup_completed");          // → { status: "test_received" }
await TrustTrack.test("event_registration_completed");
await TrustTrack.test("competition_registration_completed");
await TrustTrack.test("application_submitted");
await TrustTrack.test("payment_completed");
```

**Admin › Tracking & Pixels** marks each event **Verified** only after a real request has arrived. A snippet merely existing never counts as verification.

**Full attribution test (staging).**

1. In TrustTrack, create a test campaign whose destination is your staging page and whose events include the one under test. Approve a test partner and generate their link.
2. In a fresh incognito window, open the partner link. You should land on your page with `?tt_click_id=CLK_…`, and the parameter should disappear after load.
3. In the console, `TrustTrack.getClickId()` should return that ID.
4. Complete the real flow (signup, registration, etc.).
5. With `?tt_debug=1`, or after calling `TrustTrack.debug(true)` before step 4, the console shows `server: accepted`.
6. **Admin › Conversions** shows the conversion for the right partner and campaign, with the commission marked pending.

If TrustTrack runs with `ENABLE_DEMO=true` (staging only), the synthetic sandbox at `/demo` demonstrates this full flow without any Unstop code.

## 10. Verifying attribution

* **Admin › Conversions → open a conversion.** This shows the Click ID, event ID, partner, campaign, seconds from click to conversion, risk signals, the originating click (time, link or QR, device) and every pixel request seen for that Click ID.
* **Admin › Tracking & Pixels → Pixel request log.** This shows every request and its outcome.
* Debug mode calls `pixel.json` instead of `pixel.gif` and returns the outcome without any partner data.

## 11. Identifying duplicate events

| Where | What it means |
|---|---|
| Browser: `skipped_duplicate` | Same `event_id` already fired in this browser (reload, double click) |
| Server: `duplicate_event` | Same `event_id` already recorded. This is harmless and idempotent. |
| Server: `duplicate_conversion` | The same click already converted for this event type but a **different** `event_id` arrived. This is flagged as possible conversion stuffing and contributes to fraud scoring. |

A frequent cause of `duplicate_conversion` is firing with a random or timestamp `dedupe_key` instead of a stable record ID. One click can legitimately produce **different** event types: signup, then event registration, then payment.

## 12. Troubleshooting missing Click IDs

| Symptom | Likely cause | Fix |
|---|---|---|
| `TrustTrack` is undefined | Global snippet not on this page | Install it in the shared layout |
| `getClickId()` is `null` right after the redirect | Tracker not on the landing page, or the URL lost its query string in an internal redirect | Install on the landing page, and preserve query params in internal redirects |
| ID present on landing, missing on the success page | Different registrable domain, or host-only cookie across subdomains with `localStorage` cleared | Set `cookieDomain: ".unstop.com"`, keep the flow on unstop.com (see §3) |
| `missing_click_id` in the log | Organic visitor, expired attribution, or the user cleared storage | Expected for non-referred users |
| `invalid_click_id` | ID was edited, truncated or forged | Do not modify `tt_click_id` |
| `expired` | Conversion happened after the campaign's attribution window | Expected behaviour |
| `not_configured` | The campaign does not pay for this event | Admin adds the event to the campaign |
| `missing_event_id` | Called without `dedupe_key` and with no stored click, or with an invalid custom `event_id` | Pass a stable `dedupe_key` |
| Nothing arrives | Ad or tracker blocking, or CSP | Check the CSP allow-list (§1). Queued events retry on the next page load. |
| Consent mode on but no attribution | `TrustTrack.setConsent(true)` never called | Call it from your consent manager's "accept" callback |

---

## Public JavaScript API

```ts
TrustTrack.track(event: string, opts?: { dedupe_key?: string; event_id?: string; value?: number }): Promise<{status: string}>
TrustTrack.test(event: string): Promise<{status: string}>   // installation test, never a conversion
TrustTrack.getClickId(): string | null
TrustTrack.getAttribution(): { clicks: {id: string, ts: number}[], consent: boolean, endpoint: string }
TrustTrack.setConsent(granted: boolean): void               // false also clears stored IDs
TrustTrack.debug(on?: boolean): Config
TrustTrack.reset(): void                                     // clears stored attribution (testing)
TrustTrack.version                                           // "1.0.0"
window.addEventListener("trusttrack:ready", …)
```

## Dependencies on Unstop

| Item | Owner |
|---|---|
| Choose the exact success points for the 5 events in Unstop's code | Unstop engineering |
| Provide a stable record ID for each event (`dedupe_key`) | Unstop engineering |
| Allow the tracker domain in CSP | Unstop engineering |
| Keep `tt_click_id` intact through internal redirects on the landing route | Unstop engineering |
| Decide whether consent is required. If so, call `setConsent`. | Unstop legal/product |
| Production tracker domain and DNS (e.g. `tracker.` and `go.` subdomains) | TrustTrack ops |
