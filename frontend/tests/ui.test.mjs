// Browser tests for the existing pages. The API is mocked; no backend or model is used.
// Setup: npm install --no-save playwright@1 && npx playwright install chromium
// Run:   npm run dev   (other terminal)   then   node --test tests/ui.test.mjs
import assert from "node:assert/strict";
import { after, before, beforeEach, afterEach, test } from "node:test";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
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
const called = (method, path) => calls.filter((c) => c.method === method && c.path === path);

before(async () => { browser = await chromium.launch(); });
after(async () => { await browser.close(); });
beforeEach(async () => { page = await browser.newPage(); calls = []; });
afterEach(async () => { await page.close(); });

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
  await mock(); await open("/usage");
  await see("groq (m1): rate limited"); await see("Not reported"); await see("2 requests lack full token data");
  await page.getByRole("button", { name: "Next" }).click();
  await see("Page 2");
  await see("Not reported");
  assert.equal(called("GET", "/api/v1/usage").at(-1).query.get("skip"), "20");
});

test("usage: provider and date filters are sent, bad range is blocked", async () => {
  await mock(); await open("/usage");
  await page.getByLabel("Provider").selectOption("groq");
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
  await open("/usage");
  await see("Loading…"); await see("Checking providers…");
  await see("No AI requests recorded for these filters."); await see("No providers listed.");
});

test("usage: error states", async () => {
  await mock({ "GET /api/v1/usage/summary": [503, {}], "GET /api/v1/coach/providers": [500, {}] });
  await open("/usage");
  await see("Usage data unavailable"); await see("Provider status unavailable.");
});
