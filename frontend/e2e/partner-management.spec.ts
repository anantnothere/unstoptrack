/** PART 23 UI acceptance: directory, profile, Login as Partner, banner, exit, Mini Admin limits. */
import { expect, test, type Page } from "@playwright/test";

const ADMIN = { email: process.env.E2E_ADMIN_EMAIL || "admin@trusttrack.dev", password: process.env.E2E_ADMIN_PASSWORD || "Admin@12345" };
const MINI = { email: "mini@trusttrack.dev", password: "MiniAdmin@123" };
const TARGET = "priya@trusttrack.dev";

async function login(page: Page, u: { email: string; password: string }) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(u.email);
  await page.getByLabel("Password").fill(u.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/\/(admin|partner|agency)/);
}

test("main admin: directory → profile → login as partner → banner → exit", async ({ page }) => {
  await login(page, ADMIN);
  await page.goto("/admin/partners");
  await expect(page.getByRole("heading", { name: "Partner Management" })).toBeVisible();
  await page.getByPlaceholder("Name, email or Partner ID").fill(TARGET);
  const row = page.getByRole("row", { name: new RegExp(TARGET) });
  await expect(row).toHaveCount(1);
  await row.getByRole("link", { name: "Open" }).click();
  await expect(page.getByText("A. Personal information")).toBeVisible();
  await expect(page.getByText("C. Account information")).toBeVisible();
  const partnerUrl = page.url();

  await page.getByRole("button", { name: "Login as Partner" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText(TARGET);
  await expect(dialog).toContainText("AFF_");
  await expect(dialog.getByRole("button", { name: "Confirm & access account" })).toBeDisabled();
  await dialog.getByLabel("Reason for access (recorded in the audit log)").fill("E2E: verifying partner dashboard view");
  await dialog.getByRole("button", { name: "Confirm & access account" }).click();
  await page.waitForURL(/\/partner$/);

  const banner = page.getByTestId("impersonation-banner");
  for (const path of ["/partner", "/partner/campaigns", "/partner/links", "/partner/profile"]) {
    await page.goto(path);
    await expect(banner).toContainText("YOU ARE VIEWING THIS ACCOUNT AS ADMIN");
    await expect(banner).toContainText(TARGET);
    await expect(banner).toContainText("ADMIN_001");
  }
  // Admin pages are unreachable while impersonating
  await page.goto("/admin/fraud");
  await page.waitForURL(/\/partner$/);
  expect(await page.evaluate(() => fetch("/api/admin/overview").then((r) => r.status))).toBe(403);

  await banner.getByRole("button", { name: /Return to Admin Dashboard/ }).click();
  await page.waitForURL(partnerUrl);
  await expect(page.getByTestId("impersonation-banner")).toHaveCount(0);
  await page.getByRole("tab", { name: "Activity & notes" }).click();
  await expect(page.getByText("impersonation.ended").first()).toBeVisible();
});

test("mini admin: scoped directory, no impersonation of out-of-scope partners, no admin areas", async ({ page }) => {
  await login(page, MINI);
  await page.waitForURL(/\/admin\/partners$/);
  await expect(page.getByRole("link", { name: "Partner Management" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Fraud Intelligence" })).toHaveCount(0);
  await page.goto("/admin/fraud");
  await page.waitForURL(/\/admin\/partners$/);
  expect(await page.evaluate(() => fetch("/api/admin/fraud/overview").then((r) => r.status))).toBe(403);
  expect(await page.evaluate(() => fetch("/api/admin/team").then((r) => r.status))).toBe(403);
  // view-only grant: no Edit/Suspend/Remove buttons on profiles
  await page.getByRole("row").nth(1).getByRole("link", { name: "Open" }).click();
  await expect(page.getByRole("button", { name: "Login as Partner" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Edit partner" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Suspend" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Remove partner" })).toHaveCount(0);
});
