# Stage 3.6 completion report (24 December 2026)

## Implemented
- Assessment analytics (`GET /api/v1/usage/assessments`): totals, sport and technique distribution, result status,
  activity over time, knee, hip and visibility trends, scoped to the athlete.
- AI request analytics: provider, model, status and date filters, failures, activity over time, request log.
- AI Coach comparison of two saved assessments, using the comparison service. No model call when nothing is comparable.
- Safe Markdown in coach replies and explanations (raw HTML, links and images are not rendered).
- Consistent page design, navigation and Coming soon pages; self-hosted fonts.

## Passed
- Backend: 190 tests, with real MongoDB and real MediaPipe inference.
- Frontend: type check and build; 30 browser and Markdown tests.
- End to end through UI, API, MongoDB and MediaPipe with a stub AI provider: 10 steps.
- Conversation and usage rows survive an API restart.
- Control audit: 78 checks (see CONTROL_CHECKLIST.md).
- 13 page states at 1920x1080, 1366x768, 768x1024 and 390x844: no page-level horizontal overflow.
  axe-core reported no violations at 1366 and 390. Screenshots were reviewed by eye; very tall pages
  were cropped in review, so their lowest parts were not seen at every size.

## Failed
- None of the checks above fail on this code.
- `npm audit` reports 2 advisories (1 high, 1 moderate) in react-router 6, which this stage did not change.
  The fix is a major upgrade to 7 and was not applied.

## Not tested
- Gemini, Groq and a real Ollama model: no keys or network. The stub is not a language model, so the quality of
  real comparison explanations, and how often real output is rejected by the safety filters, are unknown.
- Screen readers, physical phones, Safari and Firefox.
- Docker images.

## Limitations
- The "no progress claims" rule is an English keyword backstop and can miss paraphrases.
- Chart checks used seeded, backdated records and public-domain photos.
- History lists 50 assessments; trends plot the newest 200; records expire after the retention period.
- MediaPipe attempted to contact play.googleapis.com during inference (blocked in the test environment).
  This looks like library telemetry; check it before handling real athlete photos.
- One hard-coded development athlete; there is no authentication.
