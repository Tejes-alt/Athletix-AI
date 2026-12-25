import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("All Stage 3 Training Arena routes are registered as live in routes.ts and main.tsx", () => {
  const routesTxt = fs.readFileSync(path.join(root, "src/app/routes.ts"), "utf8");
  const mainTxt = fs.readFileSync(path.join(root, "src/app/main.tsx"), "utf8");
  const requiredPaths = [
    "/training",
    "/training/exercises",
    "/training/workouts/new",
    "/training/plans",
    "/training/plans/create",
    "/training/recommendations",
    "/training/analytics",
    "/coach/training",
  ];
  for (const p of requiredPaths) {
    assert.ok(routesTxt.includes(`"${p}"`), `Route ${p} missing from routes.ts`);
    assert.ok(mainTxt.includes(`"${p}"`), `Route ${p} missing from main.tsx`);
  }
  assert.ok(mainTxt.includes("/training/session/:sessionId"), "Active workout dynamic route missing from main.tsx");
});

test("All Stage 3 pages connect to real backend /api/v1/ endpoints via authFetch", () => {
  const checks = [
    ["src/pages/TrainingArena.tsx", "/api/v1/training/analytics/overview"],
    ["src/pages/ExerciseLibrary.tsx", "/api/v1/exercises"],
    ["src/pages/WorkoutBuilder.tsx", "/api/v1/workouts"],
    ["src/pages/TrainingPlans.tsx", "/api/v1/training/plans"],
    ["src/pages/PlanCreate.tsx", "/api/v1/training/plans/generate"],
    ["src/pages/ActiveWorkout.tsx", "/api/v1/training/sessions/"],
    ["src/pages/AdaptiveRecommendations.tsx", "/api/v1/training/recommendations"],
    ["src/pages/TrainingAnalytics.tsx", "/api/v1/training/analytics/volume"],
    ["src/pages/CoachTraining.tsx", "/api/v1/coach/training/athletes"],
  ];
  for (const [rel, endpoint] of checks) {
    const content = fs.readFileSync(path.join(root, rel), "utf8");
    assert.ok(content.includes("authFetch"), `${rel} does not use authFetch`);
    assert.ok(content.includes(endpoint), `${rel} does not call ${endpoint}`);
  }
});
