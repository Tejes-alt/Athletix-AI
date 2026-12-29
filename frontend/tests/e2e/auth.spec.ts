import { test, expect } from "@playwright/test";

test.describe("ATHLETIX AI Authentication & Navigation", () => {
  test("login page renders and rejects invalid credentials", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();
    await page.getByLabel(/email/i).fill("nobody@example.com");
    await page.getByLabel(/password/i).fill("WrongPass!123");
    await page.getByRole("button", { name: /sign in/i }).click();
    await expect(page.getByRole("alert")).toBeVisible();
  });

  test("register page validates terms acceptance before submit", async ({ page }) => {
    await page.goto("/register");
    await expect(page.getByRole("heading", { name: /create account/i })).toBeVisible();
    await expect(page.getByRole("button", { name: /create (athlete|coach|admin) account/i })).toBeDisabled();
  });

  test("protected profile route prompts unauthenticated users to sign in", async ({ page }) => {
    await page.goto("/profile");
    await expect(page.getByRole("link", { name: /sign in/i })).toBeVisible();
  });

  test("forgot password page submits non-enumerating request", async ({ page }) => {
    await page.goto("/forgot-password");
    await page.getByLabel(/email/i).fill("test@example.com");
    await page.getByRole("button", { name: /send reset link/i }).click();
    await expect(page.getByRole("status")).toBeVisible();
  });
});
