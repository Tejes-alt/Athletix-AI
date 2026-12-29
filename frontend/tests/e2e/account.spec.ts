import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { PASSWORD, dbTool, emailedToken, fillRegistration, register, signIn, uniqueEmail, verifiedUser } from "./helpers";

const NEW_PASSWORD = "Changed!2026#Strong";

test.describe("registration and login", () => {
  test("register, reject unverified login, verify, sign in", async ({ page }) => {
    const email = uniqueEmail("reg");
    await register(page, email);
    await signIn(page, email);
    await expect(page.getByRole("alert")).toContainText(/verify your email/i);
    await page.goto(`/verify-email?token=${await emailedToken(email, "email_verification")}`);
    await expect(page.getByRole("status")).toContainText(/verified/i);
    await signIn(page, email);
    await expect(page).toHaveURL(/\/$/);
    await page.goto("/profile");
    await expect(page.getByText(email, { exact: true })).toBeVisible();
    await expect(page.getByText("athlete", { exact: true })).toBeVisible();
    await expect(page.getByText("verified", { exact: true })).toBeVisible();
  });

  test("duplicate registration is rejected", async ({ page }) => {
    const email = uniqueEmail("dup");
    await register(page, email);
    await fillRegistration(page, email);
    await expect(page.getByRole("alert")).toContainText(/unable to create account/i);
  });

  test("invalid registration is rejected", async ({ page }) => {
    await fillRegistration(page, uniqueEmail("weak"), "athlete", "alllowercase");
    await expect(page.getByRole("alert")).toBeVisible();
    await expect(page.getByRole("status")).toHaveCount(0);
  });

  test("invalid credentials are rejected", async ({ page }) => {
    await signIn(page, uniqueEmail("nobody"), "Wrong!Pass123");
    await expect(page.getByRole("alert")).toContainText(/invalid email or password/i);
  });
});

test.describe("sessions", () => {
  test("session survives reload; logout ends it and protects routes", async ({ page }) => {
    await verifiedUser(page, "session");
    await page.reload();
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("main").getByRole("link", { name: "sign in" })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("main").getByRole("link", { name: "sign in" })).toBeVisible();
    await page.goto("/coach-dashboard");
    await expect(page.getByRole("heading", { name: /coach sign-in required/i })).toBeVisible();
  });

  test("an expired access token is refreshed without signing the user out", async ({ page }) => {
    test.setTimeout(120_000);
    await verifiedUser(page, "refresh");
    await page.waitForTimeout(65_000); // ACCESS_TOKEN_MINUTES=1 for this run
    const refreshed = page.waitForResponse((r) => r.url().endsWith("/api/v1/auth/refresh"));
    await page.getByLabel("Country").fill("India");
    await page.getByRole("button", { name: "Save profile" }).click();
    expect((await refreshed).status()).toBe(200);
    await expect(page.getByRole("status")).toContainText("Profile saved.");
    // The page now re-reads everything with the stale token: several 401s at once. The session must survive them.
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(1_000);
    await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
    await page.reload();
    await expect(page.getByLabel("Country")).toHaveValue("India");
  });
});

test.describe("password recovery", () => {
  async function requestReset(page: import("@playwright/test").Page, email: string) {
    await page.goto("/forgot-password");
    await page.getByLabel("Email").fill(email);
    await page.getByRole("button", { name: "Send reset link" }).click();
    await expect(page.getByRole("status")).toBeVisible();
  }

  async function submitReset(page: import("@playwright/test").Page, token: string) {
    await page.goto(`/reset-password?token=${token}`);
    await page.getByLabel("New password", { exact: true }).fill(NEW_PASSWORD);
    await page.getByLabel("Confirm new password").fill(NEW_PASSWORD);
    await page.getByRole("button", { name: "Reset password" }).click();
  }

  test("reset the password and sign in with the new one", async ({ page }) => {
    const email = await verifiedUser(page, "reset");
    await page.getByRole("button", { name: "Sign out" }).click();
    await requestReset(page, email);
    await submitReset(page, await emailedToken(email, "password_reset"));
    await expect(page.getByRole("status")).toBeVisible();
    await signIn(page, email, PASSWORD);
    await expect(page.getByRole("alert")).toContainText(/invalid email or password/i);
    await signIn(page, email, NEW_PASSWORD);
    await expect(page).toHaveURL(/\/$/);
  });

  test("an invalid reset token is rejected", async ({ page }) => {
    await submitReset(page, "not-a-real-token");
    await expect(page.getByRole("alert")).toContainText(/invalid|expired/i);
  });

  test("an expired reset token is rejected", async ({ page }) => {
    const email = await verifiedUser(page, "expired");
    await requestReset(page, email);
    const token = await emailedToken(email, "password_reset");
    dbTool("expire-reset-tokens", email);
    await submitReset(page, token);
    await expect(page.getByRole("alert")).toContainText(/invalid|expired/i);
  });
});

test.describe("account management", () => {
  test("request an export, watch its status, download it", async ({ page }) => {
    const email = await verifiedUser(page, "export");
    await page.getByRole("tab", { name: "Privacy & Data" }).click();
    await page.getByRole("button", { name: "Request background export file" }).click();
    const jobs = page.getByRole("list", { name: "Export jobs" });
    await expect(jobs).toContainText(/ready/i, { timeout: 20_000 });
    const download = page.waitForEvent("download");
    await jobs.getByRole("button", { name: "Download" }).click();
    const data = JSON.parse(readFileSync(await (await download).path(), "utf8"));
    expect(data.user.email).toBe(email);
  });

  test("request deletion, get signed out, cancel it, sign in again", async ({ page }) => {
    const email = await verifiedUser(page, "delete");
    await page.getByRole("tab", { name: "Privacy & Data" }).click();
    await page.getByLabel("Password to delete account").fill(PASSWORD);
    await page.getByLabel("Type DELETE to confirm").fill("DELETE");
    await page.getByRole("button", { name: "Delete my account" }).click();
    await expect(page.getByRole("status")).toContainText(/deletion scheduled/i);
    await signIn(page, email);
    await expect(page.getByRole("alert")).toContainText(/scheduled for deletion/i);
    await page.getByRole("button", { name: "Cancel account deletion" }).click();
    await expect(page.getByRole("status")).toContainText(/cancelled/i);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL(/\/$/);
  });
});
