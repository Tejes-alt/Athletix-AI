// Stage 3.6 browser tests. Run like ui.test.mjs. The API is mocked.
// Set CHROME_PATH to use an installed Chrome instead of Playwright's download.
import assert from "node:assert/strict";
import { after, afterEach, before, beforeEach, test } from "node:test";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("@playwright/test");
const BASE = process.env.BASE_URL ?? "http://localhost:5173";
let browser, page, calls, table;

const when = "2026-03-01T10:00:00Z";
const list = ["a", "b"].map((id, i) => ({ assessment_id: id, created_at: `2026-03-0${i + 1}T10:00:00Z`, technique: "squat", status: "assessed", confidence: 0.9, angles: { left_knee: 90 } }));
const comparison = { comparable: true, reasons: [], cautions: ["Landmark confidence is low in at least one assessment."],
  angles: [{ name: "left_knee", earlier: 100, later: 90, change: -10 }], earlier: { created_at: when }, later: { created_at: when } };
const analytics = { total: 3, by_sport: [{ _id: "fitness", count: 3 }], by_technique: [{ _id: "squat", count: 3 }], by_status: [{ _id: "assessed", count: 2 }, { _id: "not_in_squat", count: 1 }],
  by_day: [{ _id: "2026-03-01", count: 2 }, { _id: "2026-03-04", count: 1 }], trend_truncated: false,
  trends: [{ technique: "squat", excluded: { not_assessed: 1, low_confidence: 0, no_measurements: 0 }, points: [
    { created_at: "2026-03-01T10:00:00Z", confidence: 0.9, angles: { left_knee: 100, right_knee: null, left_hip: 80, right_hip: 82 } },
    { created_at: "2026-03-04T10:00:00Z", confidence: 0.8, angles: { left_knee: 92, right_knee: 95, left_hip: 75, right_hip: 77 } }] }] };

before(async () => { browser = await chromium.launch({ executablePath: process.env.CHROME_PATH }); });
after(async () => { await browser?.close(); });
beforeEach(async () => {
  page = await browser.newPage();
  page.setDefaultTimeout(10_000);
  page.setDefaultNavigationTimeout(15_000);
  calls = [];
  table = {
    "GET /api/v1/athletes/me": [200, { id: "dev-athlete", display_name: "Development athlete", mode: "development" }],
    "GET /api/v1/analysis/history": [200, list],
    "GET /api/v1/coach/conversations": [200, []],
    "GET /api/v1/coach/providers": [200, []],
    "GET /api/v1/usage/assessments": [200, analytics],
    "GET /api/v1/usage/summary": [200, { totals: [{ requests: 0 }], by_provider: [], by_model: [{ _id: "m1", requests: 1 }], failures: [] }],
    "GET /api/v1/usage": [200, { items: [], total: 0 }],
  };
  await page.route((u) => u.pathname.startsWith("/api/"), async (route) => {
    const request = route.request(), url = new URL(request.url());
    calls.push({ method: request.method(), path: url.pathname, query: url.searchParams, body: request.postData() });
    const [status, body, delay] = table[`${request.method()} ${url.pathname}`] ?? [404, { detail: "Not mocked" }];
    if (delay) await new Promise((r) => setTimeout(r, delay));
    await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  });
});
afterEach(async () => { await page?.close(); });
const see = (text) => page.getByText(text).first().waitFor({ timeout: 4000 });
const open = (path) => page.goto(BASE + path);
const called = (method, path) => calls.filter((c) => c.method === method && c.path === path);
const last = (path) => called("GET", path).at(-1).query;

test("analytics: charts, labels, excluded note and data table", async () => {
  await open("/usage");
  for (const name of ["Assessment activity", "Sport distribution", "Technique distribution", "Knee angle by assessment", "Hip angle by assessment", "Landmark visibility by assessment"])
    await page.getByRole("figure", { name }).waitFor();
  await see("Assessments per day, 3 in total.");
  await see("1 squat assessment is left out of the trend");
  await see("not athlete progress");
  await page.getByText("Data table: Knee angle by assessment").click();
  await see("Not measured");
  const chart = page.getByRole("img", { name: /Knee angle by assessment/ });
  await chart.focus(); await page.keyboard.press("ArrowRight");
  await see("Left knee 100° · Right knee not measured");
  assert.equal(last("/api/v1/usage/assessments").get("tz").length > 0, true);
});

test("analytics: loading, empty, error and retry", async () => {
  table["GET /api/v1/usage/assessments"] = [200, { ...analytics, total: 0, trends: [] }, 500];
  await open("/usage"); await see("Loading assessment analytics…"); await see("No saved assessments in this period.");
  table["GET /api/v1/usage/assessments"] = [503, { detail: "Database unavailable" }];
  await page.getByRole("button", { name: "Last 7 days" }).click();
  await see("Assessment analytics unavailable: HTTP 503");
  table["GET /api/v1/usage/assessments"] = [200, analytics];
  await page.getByRole("button", { name: "Retry" }).click();
  await page.getByRole("figure", { name: "Sport distribution" }).waitFor();
});

test("analytics: date presets and fields reach the API; bad range is blocked", async () => {
  await open("/usage"); await page.getByRole("figure", { name: "Sport distribution" }).waitFor();
  for (const [label, days] of [["Last 7 days", 7], ["Last 30 days", 30]]) {
    await Promise.all([page.waitForRequest((r) => r.url().includes("/usage/assessments?")), page.getByRole("button", { name: label }).click()]);
    const q = last("/api/v1/usage/assessments");
    assert.equal(Math.round((new Date(q.get("end")) - new Date(q.get("start"))) / 86400000), days);
    assert.equal(await page.getByRole("button", { name: label }).getAttribute("aria-pressed"), "true");
  }
  await Promise.all([page.waitForRequest((r) => r.url().includes("/usage/assessments?") && !r.url().includes("start=")), page.getByRole("button", { name: "All time" }).click()]);
  await page.getByLabel("From date").fill("2026-03-05"); await page.getByLabel("To date").fill("2026-03-01");
  await see("The From date must be on or before the To date.");
});

test("analytics: tabs work from the keyboard; model and status filters are sent", async () => {
  await open("/usage");
  await page.getByRole("tab", { name: "Assessments" }).focus(); await page.keyboard.press("ArrowRight");
  assert.equal(await page.getByRole("tab", { name: "AI requests" }).getAttribute("aria-selected"), "true");
  await page.getByLabel("Model", { exact: true }).selectOption("m1");
  await Promise.all([page.waitForRequest((r) => r.url().includes("status=timeout")), page.getByLabel("Status", { exact: true }).selectOption("timeout")]);
  assert.equal(last("/api/v1/usage/summary").get("model"), "m1");
});

test("coach: compare two assessments, with table, cautions and request body", async () => {
  table["POST /api/v1/coach/chat"] = [200, { conversation_id: "c", message: { role: "assistant", content: "The left knee differs by 10°.", timestamp: when, provider: "groq", model: "m", comparison } }];
  await open("/coach");
  await page.getByRole("button", { name: "Explain the differences between my two latest assessments." }).click();
  assert.equal(await page.getByLabel("First assessment").inputValue(), "a");
  assert.equal(await page.getByLabel("Second assessment").inputValue(), "b");
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByRole("cell", { name: "-10°" }).waitFor(); await see("Landmark confidence is low");
  const body = JSON.parse(called("POST", "/api/v1/coach/chat")[0].body);
  assert.deepEqual(body.compare_ids, ["a", "b"]); assert.equal(body.assessment_id, undefined);
});

test("coach: comparison needs two different assessments; deep link preselects them", async () => {
  await open("/coach");
  await page.getByRole("radio", { name: "Compare two" }).check();
  await page.getByLabel("Message").fill("compare");
  await page.getByLabel("First assessment").selectOption("a"); await page.getByLabel("Second assessment").selectOption("a");
  await see("Choose two different assessments.");
  assert.ok(await page.getByRole("button", { name: "Send" }).isDisabled());
  table["GET /api/v1/analysis/compare"] = [200, comparison];
  await open("/lab/compare");
  await page.getByLabel("First assessment").selectOption("b"); await page.getByLabel("Second assessment").selectOption("a");
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await page.getByRole("link", { name: "Discuss with AI Coach" }).click();
  await see("The coach will use the measured comparison");
  assert.equal(await page.getByLabel("First assessment").inputValue(), "b");
  assert.ok(await page.getByRole("button", { name: "Send" }).isEnabled());
});

test("duplicate requests: repeated shortcut and double click send once", async () => {
  table["POST /api/v1/coach/chat"] = [503, { detail: "All AI providers failed." }, 400];
  await open("/coach");
  await page.getByLabel("Message").fill("hi"); await page.getByLabel("Message").focus();
  await page.keyboard.press("Control+Enter"); await page.keyboard.press("Control+Enter");
  await see("All AI providers failed.");
  await page.getByRole("button", { name: "Retry" }).dblclick(); await page.waitForTimeout(700);
  assert.equal(called("POST", "/api/v1/coach/chat").length, 2);
});

test("coach: list and history load errors can be retried; Retry label only for a failed send", async () => {
  table["GET /api/v1/coach/conversations"] = [503, { detail: "Database unavailable" }];
  await open("/coach"); await see("Database unavailable");
  await page.getByRole("button", { name: "Send" }).waitFor();
  table["GET /api/v1/coach/conversations"] = [200, []];
  await page.getByRole("button", { name: "Retry" }).click(); await see("No conversations yet.");
});

test("navigation: every item opens a page with one h1 and its own title", async () => {
  await page.setViewportSize({ width: 1366, height: 768 }); await open("/");
  await page.getByRole("button", { name: "More Tools" }).click();
  const names = ["Performance Lab", "New Assessment", "Assessment History", "Technique Comparison", "AI Coach", "Training Arena", "Training Plans", "Athlete Evolution", "Digital Twin", "Research Lab", "Usage Analytics", "Settings", "Overview"];
  for (const name of names) {
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: new RegExp(`^${name}( Soon)?$`) }).click();
    await page.waitForFunction((n) => document.title.startsWith(n), name);
    await page.locator("h1").first().waitFor();
    assert.equal(await page.locator("h1").count(), 1, name);
    assert.equal(await page.getByText("Check the address").count(), 0, name);
  }
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await page.getByRole("link", { name: "Usage Analytics" }).click(); await see("Days are shown in your time zone");
});

test("navigation: skip link, mobile menu, Escape and unknown address", async () => {
  await page.setViewportSize({ width: 390, height: 844 }); await open("/settings");
  await see("Account, data retention");
  await page.keyboard.press("Tab"); assert.equal(await page.evaluate(() => document.activeElement.textContent), "Skip to content");
  const menu = page.getByRole("button", { name: "Toggle navigation" });
  await menu.click(); assert.equal(await menu.getAttribute("aria-expanded"), "true");
  await page.keyboard.press("Escape"); assert.equal(await menu.getAttribute("aria-expanded"), "false");
  await menu.click(); await page.getByRole("link", { name: "AI Coach" }).click();
  assert.equal(await menu.getAttribute("aria-expanded"), "false");
  await open("/nowhere"); await see("Check the address or choose a page from the menu.");
});

test("a page that fails to render keeps the navigation usable", async () => {
  table["GET /api/v1/analysis/history"] = [200, [{ assessment_id: "broken", created_at: when }]];
  await page.setViewportSize({ width: 1366, height: 768 }); await open("/");
  await see("This page could not be displayed.");
  await page.getByRole("link", { name: "Settings" }).click(); await see("Account, data retention, security sessions, and preferences require an authenticated session.");
});

test("coach: text typed while waiting survives the reply", async () => {
  table["POST /api/v1/coach/chat"] = [200, { conversation_id: "c", message: { role: "assistant", content: "Reply here.", timestamp: when } }, 600];
  await open("/coach");
  await page.getByLabel("Message").fill("first"); await page.getByRole("button", { name: "Send" }).click();
  await page.getByLabel("Message").fill("next question");
  await see("Reply here.");
  assert.equal(await page.getByLabel("Message").inputValue(), "next question");
});
