// Browser test for the Knowledge Base, API mocked. Run with `npm run dev` in another terminal.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("@playwright/test");
const BASE = process.env.BASE_URL ?? "http://localhost:5173";

test("filters, details, upload, approve, reject, delete", async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH });
  const calls = [];
  const doc = (id, sport, extra) => ({ doc: id, title: `Title ${id}`, author: "A", url: "u", topic: "t", sport, chunks: 1, added: "2026-03-01", ...extra });
  const adminUser = { id: "admin-1", full_name: "Admin User", email: "admin@example.com", role: "admin", status: "active", email_verified: true };
  try {
    const context = await browser.newContext();
    const page = await context.newPage();
    page.setDefaultTimeout(10_000);
    page.setDefaultNavigationTimeout(15_000);
    await page.route("**/api/v1/auth/refresh", (route) =>
      route.fulfill({ json: { access_token: "test-admin-token", expires_in: 900, csrf_token: "test-csrf", user: adminUser } }),
    );
    await page.route("**/api/v1/evolution/notifications", (route) => route.fulfill({ json: { items: [] } }));
    await page.route("**/api/v1/athletes/me", (route) => route.fulfill({ json: { id: "admin-1", display_name: "Admin User", mode: "production" } }));
    await page.route("**/api/v1/knowledge**", (route) => {
      const request = route.request();
      const method = request.method();
      const pathname = new URL(request.url()).pathname;
      if (pathname.endsWith("/ingestions")) return route.fulfill({ json: [] });
      if (pathname.endsWith("/stats")) {
        return route.fulfill({
          json: {
            embedding_model: "nomic-embed-text",
            collection_name: "athletix_kb",
            chroma_status: "ok",
            total_documents: 2,
            total_chunks: 2,
            approved_documents: 1,
            pending_documents: 1,
            rejected_documents: 0,
            superseded_documents: 0,
            sports_count: 2,
            topics_count: 1,
            queue: {},
          },
        });
      }
      if (pathname.endsWith("/chunks")) return route.fulfill({ json: { items: [], total: 0 } });
      calls.push(method);
      if (method === "DELETE") return route.fulfill({ status: 204 });
      if (method === "PATCH") return route.fulfill({ json: { reviewer: adminUser.email } });
      if (method === "POST") return route.fulfill({ json: { chunks: 1, duplicate: false } });
      return route.fulfill({ json: [doc("a", "tennis"), doc("b", "golf", { review_status: "approved", verified: true })] });
    });
    page.on("dialog", (d) => d.accept());

    // Unauthenticated users are gated by RBAC.
    await page.goto(`${BASE}/knowledge`);
    await page.getByText("Administrator sign-in required").waitFor();

    // Authenticated admin can filter, inspect, approve, reject, delete, and upload sources.
    await context.addCookies([{ name: "athletix_csrf", value: "test-csrf", url: BASE }]);
    await page.reload();
    await page.getByLabel("Filter by sport").selectOption("golf");
    await page.getByLabel("Filter by status").selectOption("approved");
    assert.equal(await page.getByRole("button", { name: "Title a" }).count(), 0);
    await page.getByRole("button", { name: "Title b" }).click();
    await page.getByRole("region", { name: "Document details" }).getByText("approved", { exact: true }).waitFor();
    for (const name of ["Approve", "Reject", "Delete"]) {
      await page.getByRole("button", { name, exact: true }).click();
      await page.waitForLoadState("networkidle");
    }
    await page.getByRole("tab", { name: "Upload Documents" }).click();
    await page.getByLabel("Source files").setInputFiles(["1.txt", "2.txt"].map((name) => ({ name, mimeType: "text/plain", buffer: Buffer.from(name) })));
    for (const n of ["title", "author", "url", "topic"]) await page.getByLabel(n, { exact: true }).fill("v");
    await page.getByRole("button", { name: "Upload & Queue Ingestion" }).click();
    await page.getByText("2 of 2 file(s) submitted.").waitFor();
    assert.deepEqual(["PATCH", "DELETE", "POST"].map((m) => calls.filter((c) => c === m).length), [2, 1, 2]);
  } finally {
    await browser.close();
  }
});
