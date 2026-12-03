/**
 * PART 24 acceptance demonstration, driven entirely through the browser:
 * admin UI -> partner UI -> two anonymous visitors on the synthetic Unstop site running the
 * real trusttrack.js -> conversions attributed -> dashboards updated -> isolation enforced.
 *
 * Requires: backend on API_URL (default http://localhost:8000, ENABLE_DEMO=true) and the
 * frontend on E2E_BASE_URL (default http://localhost:3000). Admin credentials from the demo seed.
 */
import { expect, test, type Browser, type Page } from "@playwright/test";

const API = process.env.API_URL || "http://localhost:8000";
const ADMIN = { email: process.env.E2E_ADMIN_EMAIL || "admin@trusttrack.dev", password: process.env.E2E_ADMIN_PASSWORD || "Admin@12345" };
const run = Date.now().toString(36);
const A = { name: `Asha ${run}`, email: `asha.${run}@e2e-trusttrack.dev`, password: "Partner@123" };
const B = { name: `Bilal ${run}`, email: `bilal.${run}@e2e-trusttrack.dev`, password: "Partner@123" };
const CAMPAIGN = `E2E Campaign ${run}`;

async function login(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/\/(admin|partner|agency)/);
}

async function register(browser: Browser, p: typeof A) {
  const page = await (await browser.newContext()).newPage();
  await page.goto("/register");
  await page.getByLabel("Full name").fill(p.name);
  await page.getByLabel("Email").fill(p.email);
  await page.getByLabel("Password").fill(p.password);
  await page.getByRole("button", { name: "Submit for approval" }).click();
  await expect(page.getByText("Registration received")).toBeVisible();
  const id = await page.locator("b.font-mono").innerText();
  await page.context().close();
  return id;
}

test("referral-to-conversion acceptance flow", async ({ browser }) => {
  // --- Admin creates and publishes a public campaign with two paid events
  const admin = await (await browser.newContext()).newPage();
  await login(admin, ADMIN.email, ADMIN.password);
  await admin.goto("/admin/campaigns/new");
  await admin.getByLabel("Campaign name").fill(CAMPAIGN);
  await admin.getByLabel("Destination URL").fill(`${API}/demo`);
  await admin.getByLabel("Status").selectOption("active");
  await admin.getByLabel("Visibility").selectOption("public");
  await admin.getByRole("button", { name: "Add event" }).click();
  await admin.getByLabel("Amount (₹)").nth(1).fill("15");
  await admin.getByRole("button", { name: "Create campaign" }).click();
  await admin.waitForURL(/\/admin\/campaigns\/\d+$/);
  const campaignId = admin.url().split("/").pop();

  // --- Two partners register and are approved by the admin
  const idA = await register(browser, A);
  const idB = await register(browser, B);
  expect(idA).not.toEqual(idB);
  for (const p of [A, B]) {
    await admin.goto("/admin/partners");
    await admin.getByPlaceholder("Name, email or Partner ID").fill(p.email);
    await admin.getByRole("row", { name: new RegExp(p.name) }).getByRole("link", { name: "Open" }).click();
    await admin.getByRole("button", { name: "Approve" }).click();
    await admin.getByRole("dialog").getByRole("button", { name: "Confirm" }).click();
    await expect(admin.getByRole("button", { name: "Suspend" })).toBeVisible(); // now active
  }

  // --- Partner A applies from the marketplace
  const pa = await (await browser.newContext()).newPage();
  await login(pa, A.email, A.password);
  await pa.goto("/partner/marketplace");
  await pa.locator(`a[href="/partner/marketplace/${campaignId}"]`).click();
  await pa.getByRole("button", { name: "Apply to campaign" }).click();
  await expect(pa.getByText("Application status:")).toBeVisible();

  // --- Admin approves A's application and directly assigns B
  await admin.goto("/admin/applications");
  await admin.getByRole("row", { name: new RegExp(CAMPAIGN) }).filter({ hasText: A.name }).getByRole("button", { name: "Review" }).click();
  await admin.getByRole("button", { name: "Approve" }).click();
  await admin.goto(`/admin/campaigns/${campaignId}`);
  await admin.getByRole("button", { name: "Assign partners" }).click();
  await admin.getByPlaceholder("Name, email, code, college, city").fill(B.name);
  await admin.getByLabel(`Select ${B.name}`).check();
  await admin.getByRole("button", { name: /^Assign \(1\)/ }).click();
  await expect(admin.getByText("1 partner(s) assigned")).toBeVisible();

  // --- Both partners generate unique referral links (+ QR) for the same campaign
  const pb = await (await browser.newContext()).newPage();
  await login(pb, B.email, B.password);
  const links: Record<string, string> = {};
  for (const [name, page] of [["A", pa], ["B", pb]] as const) {
    await page.goto("/partner/campaigns");
    const card = page.locator("div.p-5", { hasText: CAMPAIGN });
    await card.getByRole("button", { name: "Generate referral link" }).click();
    links[name] = (await card.locator("code").first().innerText()).trim();
    await page.goto("/partner/qr");
    await expect(page.getByAltText(`QR code for ${CAMPAIGN}`)).toBeVisible();
  }
  expect(links.A).toMatch(/\/r\/[a-z2-9]{10}$/);
  expect(links.A).not.toEqual(links.B);

  // --- Two anonymous visitors click the links and land on the synthetic Unstop site
  const userA = await (await browser.newContext({ userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36" })).newPage();
  const userB = await (await browser.newContext({ userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1" })).newPage();
  const clickIds: Record<string, string> = {};
  for (const [name, page] of [["A", userA], ["B", userB]] as const) {
    await page.goto(links[name]);
    await page.waitForFunction(() => (window as any).TrustTrack?.getClickId?.());
    clickIds[name] = await page.evaluate(() => (window as any).TrustTrack.getClickId());
    expect(page.url()).not.toContain("tt_click_id"); // tracker cleans the URL after capture
  }
  expect(clickIds.A).toMatch(/^CLK_/);
  expect(clickIds.A).not.toEqual(clickIds.B);

  // Persistence across pages, then success-state events. A uses debug (server status), B the plain GIF pixel.
  await userA.getByRole("link", { name: "Sign up" }).first().click();
  expect(await userA.evaluate(() => (window as any).TrustTrack.getClickId())).toEqual(clickIds.A);
  await userA.evaluate(() => (window as any).TrustTrack.debug(true));
  await userA.getByRole("button", { name: "Create account" }).click();
  await expect(userA.locator("#tt-log")).toContainText("signup_completed → accepted");

  await userB.getByRole("link", { name: "Event" }).first().click();
  await userB.getByRole("button", { name: "Register for event" }).click();
  await expect(userB.locator("#tt-log")).toContainText("event_registration_completed → sent");

  // Browser-side duplicate suppression
  const dup = await userA.evaluate(async () => {
    const t = (window as any).TrustTrack;
    await t.track("application_submitted", { dedupe_key: "same-record" });
    return (await t.track("application_submitted", { dedupe_key: "same-record" })).status;
  });
  expect(dup).toEqual("skipped_duplicate");

  // --- Admin sees both conversions, correctly attributed (application_submitted isn't configured, so not created)
  const adminConvs = () => admin.evaluate((cid) => fetch(`/api/admin/conversions?campaign_id=${cid}`).then((r) => r.json()), campaignId);
  await expect.poll(async () => (await adminConvs()).total).toBe(2);
  const adminConv = await adminConvs();
  const byClick = Object.fromEntries(adminConv.items.map((c: any) => [c.click_id + ":" + c.event_type, c]));
  expect(byClick[`${clickIds.A}:signup_completed`].partner_code).toEqual(idA);
  expect(byClick[`${clickIds.B}:event_registration_completed`].partner_code).toEqual(idB);
  expect(byClick[`${clickIds.A}:signup_completed`].commission_amount).toEqual(5);
  expect(byClick[`${clickIds.B}:event_registration_completed`].commission_amount).toEqual(15);

  // --- Pending referrals are invisible to partners until the admin approves them
  expect((await pa.evaluate(() => fetch("/api/portal/conversions").then((r) => r.json()))).total).toBe(0);
  const ids = adminConv.items.map((c: any) => c.id);
  await admin.evaluate((ids) => fetch("/api/admin/conversions/bulk", { method: "POST", headers: { "content-type": "application/json", "x-tt-csrf": "1" },
    body: JSON.stringify({ ids, status: "approved" }) }), ids);

  // --- Each partner now sees only their own, approved conversion
  const convA = await pa.evaluate(() => fetch("/api/portal/conversions").then((r) => r.json()));
  const convB = await pb.evaluate(() => fetch("/api/portal/conversions").then((r) => r.json()));
  expect(convA.items.map((c: any) => c.event_type)).toEqual(["signup_completed"]);
  expect(convB.items.map((c: any) => c.event_type)).toEqual(["event_registration_completed"]);
  expect(JSON.stringify(convA)).not.toMatch(/risk|fraud/i);

  // Dashboards reflect it: earned, not yet paid, and nothing "pending" is exposed
  await pa.goto("/partner");
  await expect(pa.getByText("You've earned")).toBeVisible();
  await expect(pa.getByText("Latest successful referrals")).toBeVisible();
  const kA = await pa.evaluate(() => fetch("/api/portal/overview").then((r) => r.json()));
  expect(kA.kpis.total_earnings).toEqual(5);
  expect(kA.kpis.paid_earnings).toEqual(0);
  expect(kA.kpis.pending_earnings).toBeUndefined();

  // --- Isolation: partners cannot reach admin pages or fraud intelligence
  await pb.goto("/admin/fraud");
  await pb.waitForURL(/\/partner$/);
  expect(await pb.evaluate(() => fetch("/api/admin/fraud/overview").then((r) => r.status))).toBe(403);
  expect(await pb.evaluate(() => fetch("/api/admin/conversions").then((r) => r.status))).toBe(403);
});
