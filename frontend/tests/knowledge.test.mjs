// Browser test for the Knowledge Base, API mocked. Run with `npm run dev` in another terminal.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("@playwright/test");

test("filters, details, upload, approve, reject, delete", async () => {
  const browser = await chromium.launch(), page = await browser.newPage(), calls = [];
  page.setDefaultTimeout(10_000);
  page.setDefaultNavigationTimeout(15_000);
  const doc = (id, sport, extra) => ({ doc: id, title: `Title ${id}`, author: "A", url: "u", topic: "t", sport, chunks: 1, ...extra });
  await page.route("**/api/v1/knowledge**", (route) => {
    const method = route.request().method();
    calls.push(method);
    if (method === "DELETE") return route.fulfill({ status: 204 });
    return route.fulfill({ json: method === "GET" ? [doc("a", "tennis"), doc("b", "golf", { review_status: "approved" })] : { chunks: 1, duplicate: false } });
  });
  page.on("dialog", (d) => d.accept("rev"));
  try {
    await page.goto(`${process.env.BASE_URL ?? "http://localhost:5173"}/knowledge`);
    await page.getByLabel("Admin token").fill("x");
    await page.getByRole("button", { name: "Load sources" }).click();
    await page.getByLabel("Filter by sport").selectOption("golf");
    await page.getByLabel("Filter by status").selectOption("approved");
    assert.equal(await page.getByRole("button", { name: "Title a" }).count(), 0);
    await page.getByRole("button", { name: "Title b" }).click();
    await page.getByText("approved (active)").waitFor();
    for (const name of ["Approve", "Reject", "Delete"]) {
      await page.getByRole("button", { name, exact: true }).click();
      await page.waitForLoadState("networkidle");
    }
    await page.getByRole("button", { name: "Back to list" }).click();
    await page.getByLabel("Source files").setInputFiles(["1.txt", "2.txt"].map((name) => ({ name, mimeType: "text/plain", buffer: Buffer.from(name) })));
    for (const n of ["title", "author", "url", "topic"]) await page.getByLabel(n, { exact: true }).fill("v");
    await page.getByRole("button", { name: "Upload" }).click();
    await page.getByText("2 of 2 files processed.").waitFor();
    assert.deepEqual(["PATCH", "DELETE", "POST"].map((m) => calls.filter((c) => c === m).length), [2, 1, 2]);
  } finally { await browser.close(); }
});
