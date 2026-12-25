# ATHLETIX AI — Frontend Implementation Audit

> **Audit Date:** 2026-12-25  
> **Repository:** `d:\athletix-ai-ENGINEERING-FINAL`  
> **Design Source of Truth:** Approved Figma Screenshots — *Obsidian Performance System* (6 reference screens)

---

## 1. Existing Architecture Overview

| Layer | Technology | Details |
| :--- | :--- | :--- |
| **Framework** | React 18.3.1 + TypeScript ~5.6.0 (strict mode) | Single-page application |
| **Bundler / Dev Server** | Vite 6.0.0 | Proxies `/api` and `/health` to `http://localhost:8000` |
| **Routing** | `react-router-dom` 6.28.0 | `BrowserRouter` with lazy-loaded page components inside `Shell` layout |
| **Styling** | Tailwind CSS 3.4.0 + PostCSS + Autoprefixer | Custom tokens in `tailwind.config.js` & `src/styles/index.css` |
| **Typography (Current)** | `@fontsource/barlow`, `@fontsource/barlow-condensed` | Needs upgrade to `Space Grotesk`, `Inter`, and `IBM Plex Mono` |
| **Icons** | `lucide-react` 0.468.0 | Consistent stroke icon set |
| **Markdown** | `react-markdown` 10.1.0 | Safe markdown renderer (`src/components/Markdown.tsx`) with XSS protection |
| **Charts (Current)** | Custom SVG (`src/components/charts.tsx`) | `BarList`, `TimeColumns`, `TrendLines` with keyboard navigation & data tables |
| **Animation (Current)** | None (CSS transitions only) | Needs `framer-motion` with `MotionConfig reducedMotion="user"` |
| **State / Auth** | React Context (`src/context/AuthContext.tsx`) | Access token in memory, HttpOnly refresh cookie + `athletix_csrf` double-submit, deduplicated single-flight refresh |
| **Testing** | Node test runner + Playwright Chromium 1.63.0 | Unit/integration specs in `frontend/tests/` |

---

## 2. Existing Pages & Implementation Status

### Core & Auth Pages
| Route | Component | Backend Endpoint(s) | Status | Gaps / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `/` | `Dashboard.tsx` | `/api/v1/analysis/history`, `/api/v1/sports`, `/health`, plus upgrade to aggregate `/api/v1/evolution/overview`, `/api/v1/recovery/readiness`, `/api/v1/training/analytics/overview`, `/api/v1/evolution/goals` when authenticated | Working (Basic) | Missing Obsidian hero banner, KPI cards row, trends, quick actions, and live evolution/recovery/goal integration |
| `/login` | `Login.tsx` | `POST /api/v1/auth/login`, `POST /api/v1/account/cancel-deletion-with-password` | Working | Needs Obsidian polish |
| `/register` | `Register.tsx` | `POST /api/v1/auth/register` | Working | Needs Obsidian polish |
| `/verify-email` | `AuthRecovery.tsx` | `POST /api/v1/auth/verify-email`, `/resend-verification` | Working | Needs Obsidian polish |
| `/forgot-password` | `AuthRecovery.tsx` | `POST /api/v1/auth/forgot-password` | Working | Needs Obsidian polish |
| `/reset-password` | `AuthRecovery.tsx` | `POST /api/v1/auth/reset-password` | Working | Needs Obsidian polish |

### Performance Lab & Biomechanics (Stages 1, 2, 5)
| Route | Component | Backend Endpoint(s) | Status | Gaps / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `/lab`, `/lab/new`, `/lab/history` | `Lab.tsx` | `/api/v1/analysis/squat`, `/history`, `/{id}` | Working | Needs Obsidian elevation |
| `/lab/compare` | `Compare.tsx` | `/api/v1/analysis/compare` | Working | Needs Obsidian elevation |
| `/biomechanics` | `BiomechanicsDashboard.tsx` | `/api/v1/biomechanics/history`, `/{id}/timeline`, `/{id}/explain`, `/{id}/recommendations` | Basic card grid | **Major upgrade needed:** Interactive sagittal pose & joint-angle inspector with phase selector (`Touchdown`, `Midstance`, `Toe-off`, `Flight`), overlay toggle, confidence badges, ROM/consistency metrics, and historical comparisons |
| `/biomechanics/compare` | `AssessmentComparison.tsx` | `POST /api/v1/biomechanics/compare` | Basic | Needs side-by-side compatibility table & delta visualization |
| `/video-analysis` | `VideoAnalysis.tsx` | `/api/v1/video-analysis/upload`, `/analyze`, `/jobs/{id}`, `/cancel`, `/retry`, `/assets/{id}/stream`, `/history`, `/detector/status` | Basic form | **Major upgrade needed:** Real upload progress, job polling with cancel/retry, video player synced with timeline scrubber & pose overlay toggle, detector status pill |
| `/sports` | `SportIntelligence.tsx` | `/api/v1/biomechanics/sports`, `/{id}/movements`, `/{id}/recording-guidance` | Basic | Needs recording guidance drawer & Obsidian cards |

### AI Coach & Knowledge
| Route | Component | Backend Endpoint(s) | Status | Gaps / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `/coach` | `Coach.tsx` | `/api/v1/coach/chat`, `/conversations`, `/{key}`, `/explain/{id}`, `/providers` | Working | Needs elevated Obsidian conversational workspace, structured message hierarchy, clear Measured vs. AI-Generated labels, retry/follow-up polish |
| `/knowledge` | `Knowledge.tsx` | `/api/v1/knowledge/**` | Working | Admin-gated KB ingestion manager |
| `/usage` | `Usage.tsx` | `/api/v1/usage`, `/summary`, `/assessments`, `/coach/providers` | Working | Upgrade charts to Obsidian Palette (lime/cyan) while preserving `Figure`, keyboard nav & data tables |

### Training Arena (Stage 3)
| Route | Component | Backend Endpoint(s) | Status | Gaps / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `/training` | `TrainingArena.tsx` | `/api/v1/training/analytics/overview`, `/sessions/start`, `/plans` | Basic | **Major upgrade needed:** Active plan progress banner, category filter pills (`All sessions`, `Speed`, `Strength`, `Recovery`), polished session cards matching Figma, quick workout start |
| `/training/exercises` | `ExerciseLibrary.tsx` | `/api/v1/exercises` | Working | Obsidian styling & filter bar |
| `/training/workouts/new` | `WorkoutBuilder.tsx` | `/api/v1/workouts` | Working | Obsidian styling & template controls |
| `/training/plans` | `TrainingPlans.tsx` | `/api/v1/training/plans` | Working | Obsidian styling |
| `/training/plans/create` | `PlanCreate.tsx` | `/api/v1/training/plans/generate` | Working | Obsidian styling |
| `/training/session/:sessionId` | `ActiveWorkout.tsx` | `/api/v1/training/sessions/{id}`, `/sets`, `/complete` | Working | Make focused, distraction-free with crisp rest timer & mono set inputs |
| `/training/recommendations` | `AdaptiveRecommendations.tsx` | `/api/v1/training/recommendations` | Working | Obsidian styling |
| `/training/analytics` | `TrainingAnalytics.tsx` | `/api/v1/training/analytics/volume` | Working | Upgrade charts to Recharts / Obsidian |
| `/coach/training` | `CoachTraining.tsx` | `/api/v1/coach/training/athletes` | Working | Obsidian styling |

### Athlete Evolution, Digital Twin & Intelligence (Stage 4)
| Route | Component | Backend Endpoint(s) | Status | Gaps / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `/athlete` | `AthleteEvolution.tsx` | `/api/v1/evolution/overview`, `/trends`, `/insights/generate`, `/milestones` | Basic | **Major upgrade needed:** 4 KPI cards with tinted icon badges & delta pills, interactive spline `Performance Trends` chart with `7D / 30D / 90D / 6M / 1Y / ALL` segmented control, baselines, strengths/weaknesses |
| `/athlete/twin` | `DigitalTwin.tsx` | `/api/v1/digital-twin`, `/history`, `/compare`, `/recalculate`, `/snapshots/{id}/restore` | Basic | Upgrade to scientifically credible Digital Twin profile with provenance badges, radar/dimension visualization, version diff comparison, snapshot restore |
| `/athlete/intelligence` | `PerformanceIntelligence.tsx` | `/api/v1/evolution/insights`, `/plateaus`, `/regressions`, `/compare` | Basic | Upgrade with trend comparison cards, evidence tags, and period selector |
| `/athlete/forecasts` | `Forecasts.tsx` | `/api/v1/evolution/forecasts`, `/generate` | Basic | Add interactive confidence-band chart (explicitly showing 95% CI & data limitations) |
| `/athlete/goals` | `Goals.tsx` | `/api/v1/evolution/goals`, `/{id}`, `/{id}/progress` | Basic | Add editing, progress bars, category filter, milestones, status badges |
| `/athlete/recovery` | `Recovery.tsx` | `/api/v1/recovery/readiness`, `/history`, `/observations` | Basic | Add readiness trend chart, training load context, clear self-reported limitation notice |
| `/athlete/reports` | `Reports.tsx` | `/api/v1/evolution/reports`, `/generate`, `/{id}`, `/{id}/download` | Basic | Add report preview modal, download progress feedback, report type cards |

### Research Lab (Stage 6)
| Route | Component | Backend Endpoint(s) | Status | Gaps / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `/research` | `ResearchLab.tsx` | `/api/v1/research/dashboard`, `/projects`, `/hypotheses`, `/experiments`, `/cohorts`, `/participants`, `/datasets`, `/import-csv`, `/analyses`, `/power-analysis`, `/findings`, `/collaboration`, `/reports`, `/assistant` | Basic long form | **Bug:** Missing from `live` array in `routes.ts`. **Major upgrade needed:** Figma-faithful two-column experiment/project comparison workspace with condition bar charts, tabbed scientific lab panels (Overview, Hypotheses, Experiments, Cohorts, Datasets, Statistics & Power, Findings, Reports, AI Assistant), descriptive vs. associative vs. causal tags |

### Account, Coach & Admin
| Route | Component | Backend Endpoint(s) | Status | Gaps / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `/profile` (alias `/settings`) | `Profile.tsx` | `/api/v1/athletes/me/*`, `/api/v1/auth/sessions`, `/change-password`, `/logout-all`, `/audit-events`, `/api/v1/account/*` | Working | Add `/settings` route alias; organize into clean tabbed Settings interface (Profile, Security & Sessions, Preferences, Notifications, Coaches & Integrations, Privacy & Exports, Danger Zone) |
| `/coach-dashboard` | `CoachDashboard.tsx` | `/api/v1/coaches/me/*`, `/api/v1/relationships/*` | Working | Obsidian styling & role check |
| `/admin` | `Admin.tsx` | `/api/v1/admin/users`, `/audit-events` | Working | Obsidian styling & role check |

---

## 3. Issues & Disconnected Elements Found

1. **Missing `live` route flag**: `/research` is registered in `routes` and `main.tsx` but omitted from `live` in `src/app/routes.ts`, causing a "Soon" badge in the sidebar.
2. **Missing route aliases**: Existing E2E/UI tests navigate to `/settings` and `/training/plan` — adding clean redirects/aliases (`/settings` → `Profile`, `/training/plan` → `TrainingPlans`) ensures zero dead links.
3. **Color/Font mismatch**: Current frontend uses deep navy (`#060c18`) + Barlow + bright cyan (`#2fd9f4`). Approved Figma uses **Obsidian Performance** (`#090B0F` / `#10141B` / `#161C25` / `#1C2430`, lime `#C6F36A`, cyan `#56D6E8`, Space Grotesk + Inter + IBM Plex Mono).
4. **No centralized auth-aware API helper for Evolution/Biomechanics/Research/Training**: Each page duplicates `authFetch(...)` + error parsing.
5. **No Global Shell features from Figma**: Missing expandable/collapsible branded sidebar with `PERFORMANCE OS` subtitle, workspace badge, section grouping, top breadcrumb bar, global search trigger (`Ctrl+K`), live `SYSTEM ONLINE` indicator backed by `/health`, notifications popover wired to `/api/v1/evolution/notifications`, and user profile menu with role badge.
6. **No Framer Motion transitions or Recharts**: Pages jump immediately with static inline SVGs or raw div bars.

---

## 4. Design Reference Mapping (Approved Figma → Application)

| Figma Screenshot | Application Route | Key Visual Elements to Preserve & Elevate |
| :--- | :--- | :--- |
| Overview | `/` | Dramatic dark-grid sprinter hero with pose-tracking SVG overlay, `MOTION INTELLIGENCE` eyebrow, `Understand Your Movement. Engineer Your Performance.` (lime accent), `Explore Biomechanics →` lime CTA, `POSE TRACKING / 01` pill, date range selector, 4 KPI cards row, recent activity & quick actions |
| Athlete Evolution | `/athlete` | `LONGITUDINAL ANALYSIS` eyebrow, 4 KPI cards with tinted lime/cyan icon boxes & delta pills, `Performance Trends` card with `7D / 30D / 90D` segmented control, smooth lime/cyan spline chart with dashed gridlines & tooltips |
| Training Arena | `/training` | `TRAINING BLOCK / 01` eyebrow, active plan banner with completion progress bar, filter pills (`All sessions`, `Speed`, `Strength`, `Recovery`), clean bordered session cards with icons, load tags, durations, and `View workout` actions |
| Biomechanics | `/biomechanics` | `MOTION INTELLIGENCE` eyebrow, `Open replay` action, dark-grid sagittal capture canvas with articulated pose overlay & `Overlay on` toggle, right-hand phase readout (`Hip / Knee / Ankle` in lime mono), bottom phase buttons (`Touchdown`, `Midstance`, `Toe-off`, `Flight`) |
| Video Analysis | `/video-analysis` | Same dark-grid capture & overlay workspace enhanced with video playback scrubber (lime progress track, mono timestamp), play/pause control, upload dropzone, job progress/cancel/retry, and phase jump buttons |
| Research Lab | `/research` | `PERFORMANCE RESEARCH` eyebrow, split two-column layout: experiment/project selector list on left (active lime tint/border + chevron) and structured comparison card on right with cyan/lime horizontal metric bars, mono values, and baseline delta callout |

---

## 5. Phased Implementation Plan

1. **Phase 1 (Complete):** Repository audit, API route inventory, design mapping, `FRONTEND_IMPLEMENTATION_AUDIT.md`.
2. **Phase 2:** Obsidian Performance design system (`tailwind.config.js`, `index.css`, fonts: Space Grotesk, Inter, IBM Plex Mono), `MotionConfig`, centralized `apiClient.ts`, upgraded UI primitives (`ui.tsx`, `charts.tsx`, `PoseVisualizer.tsx`), and cohesive global `Shell.tsx` (branded collapsible sidebar, breadcrumbs, global search `⌘K`, live `SYSTEM ONLINE` pill, notifications popover, profile menu).
3. **Phase 3:** `Dashboard.tsx` (Overview with generated sprinter hero & live multi-endpoint telemetry) and `Coach.tsx` (elevated conversational coaching interface).
4. **Phase 4:** `TrainingArena.tsx` and all Stage 3 training workflow pages (`ExerciseLibrary`, `WorkoutBuilder`, `TrainingPlans`, `PlanCreate`, `ActiveWorkout`, `AdaptiveRecommendations`, `TrainingAnalytics`, `CoachTraining`).
5. **Phase 5:** `AthleteEvolution.tsx`, `DigitalTwin.tsx`, `PerformanceIntelligence.tsx`, `Forecasts.tsx`.
6. **Phase 6:** `BiomechanicsDashboard.tsx`, `VideoAnalysis.tsx`, `AssessmentComparison.tsx`, `SportIntelligence.tsx`.
7. **Phase 7:** `Recovery.tsx`, `ResearchLab.tsx`, `Goals.tsx`, `Reports.tsx`.
8. **Phase 8:** `Profile.tsx` (full tabbed Settings + `/settings` alias), Auth pages, `CoachDashboard.tsx`, `Admin.tsx`, `Usage.tsx`, `Lab.tsx`, `Compare.tsx`, `Knowledge.tsx`.
9. **Phase 9:** Backend integration audit, error/empty state verification, zero-mock-data check.
10. **Phase 10:** TypeScript check, production build, unit tests, Playwright Chromium visual & functional audit across desktop/laptop/tablet/mobile, plus all final deliverable reports (`FRONTEND_DESIGN_SYSTEM.md`, `FRONTEND_API_INTEGRATION_REPORT.md`, `FRONTEND_TEST_RESULTS.md`, `FRONTEND_ACCEPTANCE_MATRIX.md`).
