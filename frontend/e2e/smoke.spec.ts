/**
 * Playwright smoke outline — skips when no server URL is configured.
 *
 * Optional setup:
 *   npm i -D @playwright/test
 *   npx playwright install chromium
 *   set PLAYWRIGHT_BASE_URL=http://localhost:3000
 *   npm run test:e2e
 */

import { test, expect } from "@playwright/test";

const baseUrl = process.env.PLAYWRIGHT_BASE_URL;
const apiBase = process.env.PLAYWRIGHT_API_BASE ?? "http://localhost:8000";

test.beforeEach(() => {
  test.skip(!baseUrl, "Set PLAYWRIGHT_BASE_URL to run e2e smoke");
});

test("home loads", async ({ page }) => {
  await page.goto(baseUrl!);
  await expect(page).toHaveTitle(/Resolve|Return|AI/i);
});

test("api health reachable from browser context", async ({ request }) => {
  const res = await request.get(`${apiBase}/health`);
  expect(res.ok()).toBeTruthy();
  const body = await res.json();
  expect(body.status).toBe("ok");
});

test("return route outline", async ({ page }) => {
  await page.goto(`${baseUrl!}/return`);
  await expect(page.locator("body")).toBeVisible();
});

test("ops route outline", async ({ page }) => {
  await page.goto(`${baseUrl!}/ops`);
  await expect(page.locator("body")).toBeVisible();
});