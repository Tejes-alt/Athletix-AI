// Browser tests for the existing pages. The API is mocked; no backend or model is used.
// Setup: npm ci && npx playwright install chromium
// Run:   npm run dev   (other terminal)   then   node --test tests/ui.test.mjs
import assert from "node:assert/strict";
import os from "node:os";
import path from "node:path";
import { after, before, beforeEach, afterEach, test } from "node:test";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("@playwright/test");
const BASE = process.env.BASE_URL ?? "http://localhost:5173";
let browser, page, calls;

const conversation = { conversation_id: "c1", title: "Serve help", sport: "tennis" };
const reply = { role: "assistant", content: "Toss a little higher.", timestamp: "2026-03-01T10:00:00Z", provider: "groq", model: "m1",
  feedback: { summary: "Toss a little higher.", safety_notes: ["Warm up first."] } };
const totals = { requests: 2, successful: 1, failed: 1, fallbacks: 1, input_tokens: null, output_tokens: 7, average_ms: 12.4, missing_token_data: 2 };

/** routes: { "METHOD /path": [status, body, delayMs] } */
async function mock(routes = {}) {
  const table = {
    "GET /api/v1/athletes/me": [200, { id: "dev-athlete", display_name: "Development athlete", mode: "development" }],
    "GET /api/v1/analysis/history": [200, []],
    "GET /api/v1/coach/conversations": [200, []],
    "GET /api/v1/usage/assessments": [200, { total: 0, by_sport: [], by_technique: [], by_status: [], by_day: [], trends: [], trend_truncated: false }],
    "GET /api/v1/coach/providers": [200, [{ provider: "groq", model: "m1", status: "rate_limited" }]],
    "GET /api/v1/usage/summary": [200, { totals: [totals], by_provider: [{ _id: "groq", requests: 2 }], by_model: [{ _id: "m1", requests: 2 }], failures: [] }],
    "GET /api/v1/usage": [200, { items: [{ provider: "groq", model: "m1", status: "ok", duration_ms: 12, created_at: "2026-03-01T10:00:00Z" }], total: 25 }],
    ...routes,
  };
  await page.route((u) => u.pathname.startsWith("/api/"), async (route) => {
    const request = route.request(), url = new URL(request.url());
    calls.push({ method: request.method(), path: url.pathname, query: url.searchParams, body: request.postData() });
    const [status, body, delay] = table[`${request.method()} ${url.pathname}`] ?? [404, { detail: "Not mocked" }];
    if (delay) await new Promise((r) => setTimeout(r, delay));
    await route.fulfill(status === 204 ? { status } : { status, contentType: "application/json", body: JSON.stringify(body) });
  });
}
const see = (text) => page.getByText(text).first().waitFor({ timeout: 4000 });
const open = (path) => page.goto(BASE + path);
const openAi = async () => { await open("/usage"); await page.getByRole("tab", { name: "AI requests" }).click(); };
const called = (method, path) => calls.filter((c) => c.method === method && c.path === path);

before(async () => { browser = await chromium.launch({ executablePath: process.env.CHROME_PATH }); });
after(async () => { await browser?.close(); });
beforeEach(async () => {
  page = await browser.newPage();
  page.setDefaultTimeout(10_000);
  page.setDefaultNavigationTimeout(15_000);
  calls = [];
});
afterEach(async () => { await page?.close(); });

test("coach: empty states", async () => {
  await mock(); await open("/coach");
  await see("No conversations yet."); await see("Pick a sport and ask a question to start.");
});

test("coach: send shows loading, reply, provider and safety notes", async () => {
  await mock({ "POST /api/v1/coach/chat": [200, { conversation_id: "c1", message: reply }, 500] });
  await open("/coach");
  await page.getByLabel("Sport").selectOption("tennis");
  await page.getByLabel("Message").fill("Help my serve");
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByRole("status").waitFor();
  await see("Toss a little higher."); await see("Warm up first."); await see("groq (m1)");
  assert.deepEqual(JSON.parse(called("POST", "/api/v1/coach/chat")[0].body), { message: "Help my serve", sport: "tennis" });
  assert.equal(await page.getByLabel("Message").inputValue(), "");
});

test("coach: errors keep the draft and offer retry", async () => {
  await mock({ "POST /api/v1/coach/chat": [503, { detail: "All AI providers failed. groq: timeout" }] });
  await open("/coach");
  await page.getByLabel("Message").fill("Help");
  await page.getByRole("button", { name: "Send" }).click();
  await see("All AI providers failed. groq: timeout");
  await page.getByRole("button", { name: "Retry" }).waitFor();
  assert.equal(await page.getByLabel("Message").inputValue(), "Help");
});

test("coach: history opens a saved conversation", async () => {
  await mock({ "GET /api/v1/coach/conversations": [200, [conversation]], "GET /api/v1/coach/conversations/c1": [200, { messages: [reply] }] });
  await open("/coach");
  await page.getByRole("button", { name: "Serve help", exact: true }).click();
  await see("Toss a little higher.");
  assert.equal(await page.getByLabel("Sport").inputValue(), "tennis");
  assert.ok(await page.getByLabel("Sport").isDisabled());
});

test("coach: deletion needs confirmation", async () => {
  await mock({ "GET /api/v1/coach/conversations": [200, [conversation]], "DELETE /api/v1/coach/conversations/c1": [204] });
  await open("/coach");
  const remove = page.getByRole("button", { name: "Delete Serve help" });
  page.once("dialog", (d) => d.dismiss()); await remove.click();
  assert.equal(called("DELETE", "/api/v1/coach/conversations/c1").length, 0);
  page.once("dialog", (d) => d.accept()); await remove.click();
  await page.waitForResponse((r) => r.url().endsWith("/coach/conversations"));
  assert.equal(called("DELETE", "/api/v1/coach/conversations/c1").length, 1);
});

test("usage: totals, provider status, missing tokens and pagination", async () => {
  await mock(); await openAi();
  await see("groq (m1): rate limited"); await see("Not reported"); await see("2 requests lack full token data");
  await page.getByRole("button", { name: "Next" }).click();
  await see("Page 2");
  await see("Not reported");
  assert.equal(called("GET", "/api/v1/usage").at(-1).query.get("skip"), "20");
});

test("usage: provider and date filters are sent, bad range is blocked", async () => {
  await mock(); await openAi();
  await page.getByLabel("Provider", { exact: true }).selectOption("groq");
  await page.getByLabel("From date").fill("2026-03-01");
  await page.getByLabel("To date").fill("2026-03-01");
  await see("Not reported");
  await page.waitForLoadState("networkidle");
  const q = called("GET", "/api/v1/usage/summary").at(-1).query;
  assert.equal(q.get("provider"), "groq");
  assert.equal(new Date(q.get("end")) - new Date(q.get("start")), 86400000);
  const before_ = called("GET", "/api/v1/usage/summary").length;
  await page.getByLabel("To date").fill("2026-02-01");
  await see("The From date must be on or before the To date.");
  assert.equal(called("GET", "/api/v1/usage/summary").length, before_);
});

test("usage: loading then empty", async () => {
  await mock({ "GET /api/v1/usage/summary": [200, { totals: [{ ...totals, requests: 0 }], by_provider: [], by_model: [], failures: [] }, 500],
    "GET /api/v1/coach/providers": [200, [], 500] });
  await openAi();
  await see("Loading…"); await see("Checking providers…");
  await see("No AI requests recorded for these filters."); await see("No providers listed.");
});

test("usage: error states", async () => {
  await mock({ "GET /api/v1/usage/summary": [503, {}], "GET /api/v1/coach/providers": [500, {}] });
  await openAi();
  await see("Usage data unavailable"); await see("Provider status unavailable.");
});

test("coach: suggested prompt attaches the latest assessment", async () => {
  await mock({ "GET /api/v1/analysis/history": [200, [{ assessment_id: "a1", created_at: "2026-03-01T10:00:00Z" }]] });
  await open("/coach");
  await page.getByRole("button", { name: "Explain my latest squat assessment." }).click();
  assert.equal(await page.getByLabel("Assessment", { exact: true }).inputValue(), "a1");
});

test("usage: daily activity and date preset", async () => {
  await mock({ "GET /api/v1/usage/summary": [200, { totals: [totals], by_provider: [], by_model: [], failures: [], by_day: [{ _id: "2026-03-01", requests: 2 }] }] });
  await openAi(); await page.getByText("Data table: AI requests over time").click(); await page.getByRole("cell", { name: /1 Mar|Mar 1/ }).waitFor();
  await page.getByRole("button", { name: "Last 7 days" }).click();
  assert.notEqual(await page.getByLabel("From date").inputValue(), "");
});

test("coach: markdown renders and HTML stays inert", async () => {
  const content = "## Plan\n\n- **Brace**\n\n<img src=x onerror=window.pwned=1> [x](javascript:alert(1))";
  await mock({ "POST /api/v1/coach/chat": [200, { conversation_id: "c1", message: { ...reply, content, feedback: {} } }] });
  await open("/coach"); await page.getByLabel("Message").fill("hi"); await page.getByRole("button", { name: "Send" }).click();
  await page.getByRole("heading", { name: "Plan" }).waitFor();
  assert.equal(await page.locator("article img, article a").count(), 0);
  assert.equal(await page.evaluate(() => window.pwned), undefined);
});

test("compare: shows measured differences", async () => {
  const list = ["a", "b"].map((id) => ({ assessment_id: id, created_at: "2026-03-01T10:00:00Z", technique: "squat" }));
  const side = { created_at: "2026-03-01T10:00:00Z" };
  await mock({ "GET /api/v1/analysis/history": [200, list], "GET /api/v1/analysis/compare": [200, { comparable: true, reasons: [], cautions: [], angles: [{ name: "left_knee", earlier: 100, later: 90, change: -10 }], earlier: side, later: side }] });
  await open("/lab/compare");
  await page.getByLabel("First assessment").selectOption("a"); await page.getByLabel("Second assessment").selectOption("b");
  await page.getByRole("button", { name: "Compare" }).click(); await see("-10°");
});

test("layout: no page scrolls sideways at four sizes", async () => {
  await mock(); const bad = [];
  for (const [width, height] of [[1920, 1080], [1366, 768], [768, 1024], [390, 844]]) {
    await page.setViewportSize({ width, height });
    for (const routePath of ["/", "/lab", "/lab/new", "/lab/history", "/lab/compare", "/coach", "/usage", "/training", "/training/plan", "/athlete", "/athlete/twin", "/research", "/settings", "/nowhere"]) {
      await open(routePath); await page.locator("h1").first().waitFor(); await page.waitForTimeout(150);
      if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) bad.push(`${routePath} ${width}`);
      if (width === 390 || width === 1366) await page.screenshot({ path: path.join(os.tmpdir(), `shot_${width}${routePath.replace(/\//g, "_")}.png`) });
    }
  }
  assert.deepEqual(bad, []);
});
