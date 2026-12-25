# ATHLETIX AI — Obsidian Performance Design System

> **Visual Source of Truth:** Approved Figma Reference Screenshots (*ATHLETIX AI — Obsidian Performance System*)  
> **Implementation:** `frontend/tailwind.config.js` & `frontend/src/styles/index.css`

---

## 1. Color Tokens

| Token | Hex | Tailwind Utility | Usage |
| :--- | :--- | :--- | :--- |
| Primary Background | `#090B0F` | `bg-obsidian` / `bg-night` | App canvas, inputs, capture grids, modal backdrops |
| Secondary Background | `#10141B` | `bg-surface` / `bg-panel` | Standard cards, chart containers, popovers |
| Elevated Surface | `#161C25` | `bg-elevated` / `bg-raised` | Hover states, secondary buttons, segmented active tabs |
| Secondary Surface | `#1C2430` | `bg-surface-2` | Progress tracks, secondary hover fills |
| Primary Accent (Lime) | `#C6F36A` | `text-lime` / `bg-lime` | Primary CTAs, active nav, pose landmarks, key performance deltas |
| Lime Soft Fill | `#1A2411` | `bg-lime-soft` | Active sidebar item tint, KPI lime icon boxes, subtle badges |
| Secondary Accent (Cyan) | `#56D6E8` | `text-cyan` / `bg-cyan` | Secondary chart series, provenance tags, informational highlights |
| Cyan Soft Fill | `#102329` | `bg-cyan-soft` | KPI cyan icon boxes, limitation notice backgrounds |
| Primary Text | `#F1F4F7` | `text-ink` | Headings, active labels, numerical values |
| Secondary Text | `#8793A3` | `text-muted` | Supporting text, captions, inactive navigation |
| Border | `#28313D` | `border-line` | Card outlines, dividers, table rules |
| Hover Edge | `#364152` | `border-edge` | Interactive card hover & focus transitions |
| Warning | `#F5B841` | `text-warn` / `bg-warn` | Degraded system states, caution banners, plateaus |
| Danger | `#F06A6A` | `text-danger` / `bg-danger` | Errors, regressions, destructive actions |

---

## 2. Typography

All font families are bundled locally via `@fontsource/*` (zero external CDN requests required in production or offline builds).

| Role | Font Family | Weights Loaded | Usage |
| :--- | :--- | :--- | :--- |
| Display / Headings | `Space Grotesk` | 500, 600, 700 | Page titles (`h1`), section titles (`h2`), hero headlines, KPI labels |
| Interface Body | `Inter` | 400, 500, 600, 700 | Navigation, body prose, forms, descriptions |
| Technical / Metrics | `IBM Plex Mono` | 400, 500, 600 | Eyebrows, KPI values (`tabular-nums`), timestamps, joint angles, chart ticks, status pills |

---

## 3. Core Reusable Primitives (`src/components/ui.tsx`)

- **`Eyebrow`** — Mono uppercase section label with 6px status dot (lime/cyan/warn/muted).
- **`PageHeader`** — Eyebrow + `Space Grotesk` `<h1>` + supporting description + aligned action slot.
- **`KpiCard`** — Bordered Obsidian card with tinted icon box, `IBM Plex Mono` numeric readout, unit label, and optional delta pill or honest provenance footer.
- **`Badge`** — Compact mono status/provenance pill (`lime`, `cyan`, `warn`, `danger`, `violet`, `neutral`).
- **`ProgressBar`** — Accessible `role="progressbar"` bar with smooth width transition.
- **`Tabs`** — Keyboard-navigable (`ArrowLeft`, `ArrowRight`, `Home`, `End`) accessible tab strip with lime active underline.
- **`AuthGate`** — Polished unauthenticated prompt linking cleanly to `/login` and `/register` (never fakes data).
- **`Loading` / `Skeleton` / `ErrorNote` / `Empty` / `PageBoundary`** — Consistent feedback, retry, and error containment states.

---

## 4. Data Visualization & Motion

- **Charts:** `Recharts` (`AreaChart`, `ComposedChart`) for interactive longitudinal trends, recovery curves, and 95% CI forecast bands, alongside accessible SVG charts (`BarList`, `TimeColumns`, `TrendLines`) in `src/components/charts.tsx` with keyboard stepping and expandable `<details>` data tables.
- **Pose Visualizer (`src/components/PoseVisualizer.tsx`):** Gridded dark sagittal capture canvas (`bg-obs-grid`) with bone/joint rendering strictly driven by real backend landmark coordinates, synchronized with optional HTML5 `<video>` playback.
- **Motion:** Wrapped in `<MotionConfig reducedMotion="user">` from `framer-motion`. Route transitions fade/lift subtly (`160ms`, `[0.22, 1, 0.36, 1]`). Global CSS honors `@media (prefers-reduced-motion: reduce)`.

---

## 5. Accessibility & Responsiveness

- Single `<h1>` per page, semantic landmarks (`<nav>`, `<header>`, `<main>`), skip-to-content link.
- Focus rings standardized to `#C6F36A` (`:focus-visible`).
- Minimum `44px` (`2.75rem`) interactive target sizing on primary buttons and form inputs.
- Responsive breakpoints verified at **1440px (Desktop)** and **390px (Mobile)** with zero horizontal overflow.
