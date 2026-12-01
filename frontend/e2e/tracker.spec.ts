/**
 * Browser tests for /tracking/trusttrack.js itself (served by the backend at /v1/trusttrack.js).
 * Uses Playwright request interception to host tiny test pages on the tracker's origin.
 */
import { expect, test, type Page } from "@playwright/test";

const API = process.env.API_URL || "http://localhost:8000";
const PARTNER = { email: process.env.E2E_PARTNER_EMAIL || "rahul@trusttrack.dev", password: process.env.E2E_PARTNER_PASSWORD || "Partner@123" };

function host(page: Page, path: string, config: string, body = "") {
  return page.route(`${API}${path}*`, (route) => route.fulfill({
    contentType: "text/html",
    body: `<!doctype html><html><head><script>window.TrustTrackConfig = ${config};
      window.TrustTrack = window.TrustTrack || { q: [], track: function () { this.q.push(arguments); } };</script>
      <script src="${API}/v1/trusttrack.js" async></script></head><body>${body}</body></html>`,
  }));
}

async function referralLinks(request: any): Promise<string[]> {
  const r = await request.post(`${API}/api/auth/login`, { data: PARTNER });
  expect(r.ok()).toBeTruthy();
  const links = await (await request.get(`${API}/api/portal/links`)).json();
  return links.items.filter((l: any) => l.channel === "link" && l.can_promote).map((l: any) => l.url);
}

const ready = (page: Page) => page.waitForFunction(() => (window as any).TrustTrack?.__loaded, null, { timeout: 15_000 });

test("calls made before the script loads are queued and replayed", async ({ page }) => {
  await host(page, "/tt-queue.html", `{ endpoint: "${API}" }`,
    `<script>TrustTrack.track("signup_completed", { test: true });</script>`);
  const pixel = page.waitForRequest((r) => r.url().includes("/pixel.gif") && r.url().includes("test=1"));
  await page.goto(`${API}/tt-queue.html`);
  const req = await pixel;
  const u = new URL(req.url());
  expect(u.searchParams.get("event")).toBe("signup_completed");
  expect(u.searchParams.get("v")).toBe("1.0.0");
  expect(u.searchParams.get("url")).toBe(`${API}/tt-queue.html`); // no query string leaked
});

test("malformed click ids are ignored; valid ones captured and URL cleaned", async ({ page }) => {
  await host(page, "/tt-capture.html", `{ endpoint: "${API}" }`);
  await page.goto(`${API}/tt-capture.html?tt_click_id=<script>bad`);
  await ready(page);
  expect(await page.evaluate(() => (window as any).TrustTrack.getClickId())).toBeNull();
  const good = "CLK_mx4abcd1_abcdefghjk_abcdefghij";
  await page.goto(`${API}/tt-capture.html?utm_source=x&tt_click_id=${good}`);
  await ready(page);
  expect(await page.evaluate(() => (window as any).TrustTrack.getClickId())).toBe(good);
  expect(page.url()).toBe(`${API}/tt-capture.html?utm_source=x`);
  // first-party cookie mirror exists for subdomain sharing
  const cookies = await page.context().cookies(API);
  expect(cookies.find((c) => c.name === "_tt_attr")?.value).toContain(good);
});

test("consent mode holds the click id in memory until consent is granted", async ({ page }) => {
  await host(page, "/tt-consent.html", `{ endpoint: "${API}", requireConsent: true }`);
  const id = "CLK_mx4abcd2_abcdefghjk_abcdefghij";
  await page.goto(`${API}/tt-consent.html?tt_click_id=${id}`);
  await ready(page);
  expect(await page.evaluate(() => (window as any).TrustTrack.getClickId())).toBeNull();
  expect(await page.evaluate(() => localStorage.getItem("tt_attr"))).toBeNull();
  await page.evaluate(() => (window as any).TrustTrack.setConsent(true));
  expect(await page.evaluate(() => (window as any).TrustTrack.getClickId())).toBe(id);
});

test("expired local attribution is dropped", async ({ page }) => {
  await host(page, "/tt-expiry.html", `{ endpoint: "${API}", attributionDays: 30 }`);
  await page.goto(`${API}/tt-expiry.html`);
  await ready(page);
  await page.evaluate(() => {
    localStorage.setItem("tt_attr", JSON.stringify({ v: 1, clicks: [{ id: "CLK_mx4abcd3_abcdefghjk_abcdefghij", ts: Date.now() - 40 * 864e5 }] }));
  });
  expect(await page.evaluate(() => (window as any).TrustTrack.getClickId())).toBeNull();
  const r = await page.evaluate(() => (window as any).TrustTrack.track("signup_completed", { dedupe_key: "exp-1" }));
  expect(r.status).toBe("sent"); // sent without click id -> server logs missing_click_id, no conversion
});

test("headless/bot user agents never receive a Click ID", async ({ page, request }) => {
  const [link] = await referralLinks(request);
  await page.goto(link); // Playwright's default UA contains "HeadlessChrome"
  await ready(page);
  expect(await page.evaluate(() => (window as any).TrustTrack.getClickId())).toBeNull();
});

test("a second referral click is appended, not overwritten", async ({ browser, request }) => {
  const links = await referralLinks(request);
  test.skip(links.length < 2, "needs a partner with two promotable campaigns (demo seed)");
  const page = await (await browser.newContext({ userAgent: "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36" })).newPage();
  await page.goto(links[0]);
  await ready(page);
  const first = await page.evaluate(() => (window as any).TrustTrack.getClickId());
  await page.goto(links[1]);
  await ready(page);
  const attr = await page.evaluate(() => (window as any).TrustTrack.getAttribution());
  expect(attr.clicks.map((c: any) => c.id)[0]).toBe(first);
  expect(attr.clicks).toHaveLength(2);
  expect(await page.evaluate(() => (window as any).TrustTrack.getClickId())).toBe(attr.clicks[1].id);
  // the pixel carries the full history so the server can apply first-click models
  const pixel = page.waitForRequest((r) => r.url().includes("/pixel.gif"));
  await page.evaluate(() => (window as any).TrustTrack.track("signup_completed", { dedupe_key: `hist-${Date.now()}` }));
  const cids = new URL((await pixel).url()).searchParams.get("cids")!;
  expect(cids.split(",")).toEqual(attr.clicks.map((c: any) => c.id));
});

test("network failures are retried and queued for the next page load", async ({ page }) => {
  await host(page, "/tt-offline.html", `{ endpoint: "${API}" }`);
  await page.goto(`${API}/tt-offline.html`);
  await ready(page);
  await page.route(/pixel\.gif/, (route) => route.abort());
  const r = await page.evaluate(() => (window as any).TrustTrack.track("signup_completed", { dedupe_key: "offline-1" }));
  expect(r.status).toBe("queued");
  expect(await page.evaluate(() => JSON.parse(localStorage.getItem("tt_pending") || "[]").length)).toBe(1);
  await page.unroute(/pixel\.gif/);
  const resent = page.waitForRequest((q) => q.url().includes("/pixel.gif") && q.url().includes("offline-1"));
  await page.reload();
  await resent;
  expect(await page.evaluate(() => localStorage.getItem("tt_pending"))).toBeNull();
});
