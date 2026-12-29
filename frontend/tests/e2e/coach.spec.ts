import { expect, test, type Page } from "@playwright/test";
import { PASSWORD, newPage, verifiedUser } from "./helpers";

/** Call the real API as a signed-in user, for checks that have no screen of their own. */
async function apiAs(page: Page, email: string) {
  const login = await page.request.post("/api/v1/auth/login", { data: { email, password: PASSWORD } });
  const { access_token, user } = await login.json();
  return { id: user.id as string, get: (url: string) => page.request.get(url, { headers: { Authorization: `Bearer ${access_token}` } }) };
}

test("athlete onboarding, profile update and measurement", async ({ page }) => {
  const email = await verifiedUser(page, "onboard");
  await page.getByLabel("Primary sport").fill("Weightlifting");
  await page.getByLabel("Experience level").selectOption("intermediate");
  const saveResp = page.waitForResponse((r) => r.url().endsWith("/api/v1/athletes/me") && r.request().method() === "PUT");
  await page.getByRole("button", { name: "Save profile" }).click();
  expect((await saveResp).status()).toBe(200);
  await expect(page.getByRole("status")).toContainText("Profile saved.");

  await page.getByRole("tab", { name: "Measurements" }).click();
  await page.getByPlaceholder("Height (cm)").fill("180");
  await page.getByPlaceholder("Weight (kg)").fill("81");
  await page.getByRole("button", { name: "Add measurement" }).click();
  await expect(page.getByText(/180 cm · 81 kg/)).toBeVisible();

  await page.getByRole("tab", { name: "Profile & Preferences" }).click();
  await expect(page.getByLabel("Primary sport")).toHaveValue("Weightlifting");
  await expect(page.getByLabel("Experience level")).toHaveValue("intermediate");

  await page.reload();
  await expect(page.getByLabel("Primary sport")).toHaveValue("Weightlifting");
  await expect(page.getByLabel("Experience level")).toHaveValue("intermediate");

  const api = await apiAs(page, email);
  const persisted = await api.get("/api/v1/athletes/me/profile").then((r) => r.json());
  expect(persisted.primary_sport).toBe("Weightlifting");
  expect(persisted.experience_level).toBe("intermediate");
});

test("invite, assign, authorised access, refusal, consent withdrawal", async ({ browser }) => {
  const athlete = await newPage(browser), coach = await newPage(browser), stranger = await newPage(browser), probe = await newPage(browser);
  const athleteEmail = await verifiedUser(athlete, "ath");
  const coachEmail = await verifiedUser(coach, "coach", "coach");
  const strangerEmail = await verifiedUser(stranger, "other", "coach");

  await coach.goto("/coach-dashboard");
  await coach.getByPlaceholder("Athlete email").fill(athleteEmail);
  await coach.getByRole("button", { name: "Invite athlete" }).click();
  await expect(coach.getByRole("status")).toContainText("Invitation sent.");

  await athlete.reload();
  await athlete.getByRole("tab", { name: "Coaches & Access" }).click();
  await athlete.getByRole("button", { name: "Accept" }).click();
  await expect(athlete.getByRole("status")).toContainText("Invitation accepted.");
  await athlete.getByRole("tab", { name: "Profile & Preferences" }).click();
  const consent = athlete.getByLabel(/Allow assigned coaches/);
  await consent.check();
  await athlete.getByRole("button", { name: "Save profile" }).click();
  await expect(athlete.getByRole("status")).toContainText("Profile saved.");

  await coach.reload();
  await expect(coach.getByText("Alex Athlete")).toBeVisible();

  const athleteId = (await (await apiAs(probe, athleteEmail)).get("/api/v1/auth/me").then((r) => r.json())).id;
  const coachApi = await apiAs(probe, coachEmail);
  const url = `/api/v1/coaches/me/athletes/${athleteId}`;
  expect((await coachApi.get(url)).status()).toBe(200);
  expect((await (await apiAs(probe, strangerEmail)).get(url)).status()).toBe(403);
  await stranger.goto("/coach-dashboard");
  await expect(stranger.getByText("No assigned athletes yet.")).toBeVisible();

  await consent.uncheck();
  await athlete.getByRole("button", { name: "Save profile" }).click();
  await expect(athlete.getByRole("status")).toContainText("Profile saved.");
  await coach.reload();
  await expect(coach.getByText("Athlete (consent not granted)")).toBeVisible();
  await expect(coach.getByText("Alex Athlete")).toHaveCount(0);
  expect((await (await apiAs(probe, coachEmail)).get(url)).status()).toBe(403);
});
