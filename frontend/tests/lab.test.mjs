// Run like ui.test.mjs. The API is mocked.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { test } from "node:test";
const { chromium } = createRequire(import.meta.url)("@playwright/test");
const a = { assessment_id: "a1", created_at: "2026-03-01T10:00:00Z", status: "completed", confidence: 0.8, saved: true, angles: { left_knee: 92, right_knee: null },
  landmarks: { left_knee: { detected: true, visibility: 0.9 }, right_knee: { detected: false, visibility: 0.1 } }, positives: ["Good"], concerns: [], next_steps: [], limitations: [], image: { warnings: [] } };

test("lab: validate, fail, retry, report, history, delete, mobile", async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH });
  try {
    const page = await browser.newPage({ viewport: { width: 375, height: 800 } });
    page.setDefaultTimeout(10_000);
    page.setDefaultNavigationTimeout(15_000);
    let posts = 0, deletes = 0;
    await page.route((u) => u.pathname.startsWith("/api/"), (r) => {
      const m = r.request().method(), p = new URL(r.request().url()).pathname;
      if (m === "POST") return r.fulfill(++posts === 1 ? { status: 503, json: { detail: "Model unavailable" } } : { status: 201, json: a });
      if (m === "DELETE") { deletes++; return r.fulfill({ status: 204 }); }
      return r.fulfill({ json: p.endsWith("/history") ? [a] : p.endsWith("/a1") ? a : {} });
    });
    const see = (t) => page.getByText(t).first().waitFor({ timeout: 4000 });
    const noScroll = async () => assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.goto((process.env.BASE_URL ?? "http://localhost:5173") + "/lab/new");
    const input = page.getByLabel("Choose a squat photo");
    await see("Squat analysis"); await noScroll();
    await input.setInputFiles({ name: "a.txt", mimeType: "text/plain", buffer: Buffer.from("x") }); await see("Use a JPEG, PNG or WebP image");
    await input.setInputFiles({ name: "a.png", mimeType: "image/png", buffer: Buffer.from("x") }); assert.equal(posts, 0);
    await page.getByRole("button", { name: "Analyse photo" }).click(); await see("Model unavailable");
    await page.getByRole("button", { name: "Retry analysis" }).click(); await see("Not visible"); await see("Not detected"); await noScroll();
    await page.reload(); await see("Joint angles");
    page.once("dialog", (d) => d.dismiss()); await page.getByRole("button", { name: "Delete assessment" }).click(); assert.equal(deletes, 0);
    page.once("dialog", (d) => d.accept()); await page.getByRole("button", { name: "Delete assessment" }).click(); await see("Assessment deleted."); await noScroll();
    await page.getByRole("link", { name: /Open report/ }).click(); await see("Joint angles");
    await page.goBack(); await page.getByRole("heading", { name: "Assessment history" }).waitFor();
    await page.getByRole("button", { name: "Toggle navigation" }).click(); await page.getByRole("link", { name: "Overview" }).waitFor();
  } finally {
    await browser.close();
  }
});
