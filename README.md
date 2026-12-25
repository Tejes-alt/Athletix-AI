# ATHLETIX AI

Sports coaching assistant: squat-photo analysis and a general AI coach. Not medical or certified coaching advice.

## Implemented
- AI Coach: chat for six sports, saved conversations, deletion, a saved squat assessment or a comparison of two as context.
- Model providers: Gemini, Groq and Ollama with ordered fallback, JSON schema validation, health checks.
- Squat analysis from one photo (MediaPipe pose model), saved history, AI explanation of the measurements.
- Comparison of two saved assessments (measured joint-angle differences, with cautions).
- Usage analytics: assessment activity, sport and technique distribution, measurement trends; AI requests, tokens (when reported), latency and failures with date, provider, model and status filters.
- Safety: rule-based warnings on the user's message and rejection of some dangerous advice in model output.

## Not implemented (planned)
Retrieval-augmented generation (ChromaDB is only pinged by `/health`), fine-tuning, the adaptive training engine,
authentication, sports other than squat analysis, video. Pages marked "Coming soon" do nothing.

## Limitations
- One hard-coded development athlete; any `APP_ENV` other than `development` returns 401. Do not expose publicly.
- Safety checks are keyword rules in English. They miss paraphrases and are not triage.
- Squat thresholds are not scientifically validated.
- The AI request limit (10 per minute) is per backend process.
- The filter that rejects "you improved" style AI claims is an English keyword rule and can miss paraphrases.
- Trends show what each photo measured, not athlete progress. Saved assessments expire after the retention period.

## Documentation
- [Setup, tests, smoke test, demo, troubleshooting](docs/SETUP.md)
- [Architecture](docs/ARCHITECTURE.md), [API](docs/API_DESIGN.md), [Database](docs/DATABASE_DESIGN.md), [Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Stage 3.6 release report](docs/RELEASE_3.6.md), [control checklist](docs/CONTROL_CHECKLIST.md)
- [Stage 3.4 release report](docs/RELEASE_3.4.md)
