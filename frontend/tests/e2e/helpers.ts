import { expect, type Browser, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { e2eEnv } from "../../playwright.config";

export const PASSWORD = "Athletix!2026#Safe";
const here = path.dirname(fileURLToPath(import.meta.url));

export function dbTool(...args: string[]) {
  execFileSync(process.env.PYTHON || "python", [path.join(here, "db_tool.py"), ...args], { env: { ...process.env, ...e2eEnv } });
}

export const uniqueEmail = (tag: string) => `${tag}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`;

/** The link the application emailed, read from the file email adapter. */
export async function emailedToken(to: string, type: "email_verification" | "password_reset"): Promise<string> {
  let token = "";
  await expect.poll(() => {
    if (!existsSync(e2eEnv.EMAIL_OUTBOX_PATH)) return "";
    const mails = readFileSync(e2eEnv.EMAIL_OUTBOX_PATH, "utf8").trim().split("\n").map((l) => JSON.parse(l));
    token = mails.filter((m) => m.to === to && m.meta.type === type).at(-1)?.meta.token ?? "";
    return token;
  }).not.toBe("");
  return token;
}

export async function fillRegistration(page: Page, email: string, role: "athlete" | "coach" | "admin" = "athlete", password = PASSWORD, confirm = password) {
  await page.goto("/register");
  await page.getByLabel("Full name").fill(role === "coach" ? "Casey Coach" : role === "admin" ? "Alex Admin" : "Alex Athlete");
  await page.getByLabel("Email").fill(email);
  const roleLabel = role === "coach" ? "Coach" : role === "admin" ? "Admin" : "Athlete";
  await page.getByRole("radiogroup", { name: "Account role" }).getByRole("radio", { name: new RegExp(`^${roleLabel}\\b`) }).click();
  await page.getByLabel(/^Password/).fill(password);
  await page.getByLabel("Confirm password").fill(confirm);
  await page.getByLabel(/I accept the terms/).check();
  await page.getByRole("button", { name: `Create ${roleLabel} Account` }).click();
}

export async function register(page: Page, email: string, role: "athlete" | "coach" | "admin" = "athlete") {
  await fillRegistration(page, email, role);
  await expect(page.getByRole("status")).toContainText(/account created/i);
}

export async function signIn(page: Page, email: string, password = PASSWORD) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

export async function verifiedUser(page: Page, tag: string, role: "athlete" | "coach" | "admin" = "athlete") {
  const email = uniqueEmail(tag);
  await register(page, email, role);
  await page.goto(`/verify-email?token=${await emailedToken(email, "email_verification")}`);
  await expect(page.getByRole("status")).toContainText(/verified/i);
  await signIn(page, email);
  await expect(page).toHaveURL(/\/$/);
  await page.goto("/profile");
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  return email;
}

export async function newPage(browser: Browser) {
  return (await browser.newContext()).newPage();
}
