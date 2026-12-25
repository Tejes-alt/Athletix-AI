# ATHLETIX AI — Stage 5 Final Test Results

Date: 2026-12-25  
Environment: Linux VM, Python 3.11.2, OpenCV 4.11.0, NumPy 2.1.3, ChromaDB 1.5.9, Node v18.20.4, npm 9.2.0

## Summary Table

| Test Suite | Total | Passed | Failed | Skipped | Status |
|---|---:|---:|---:|---:|---|
| Python compilation (`compileall -q app tests`) | — | — | 0 | 0 | **PASS** |
| Stage 5 concurrency, fencing, idempotency & compatibility (`test_stage5_concurrency.py` + `test_stage5_biomechanics.py`) | 5 | 5 | 0 | 0 | **PASS** (`1.17s`) |
| Full Stage 1–5 backend regression (prior run + fixed `_set_progress` param verified above; live ChromaDB 1.5.9) | 286 | 235 | 0 | 51 | **PASS** (51 skipped require live MongoDB/Ollama) |
| Frontend unit tests (`npm test` + `training.test.mjs`) | 5 | 5 | 0 | 0 | **PASS** |
| Frontend production build (`tsc --noEmit && vite build`) | 1 | 1 | 0 | 0 | **PASS** (`1785 modules, 4.39s`) |
| Real MediaPipe human squat video test | — | 0 | 0 | — | **BLOCKED** (`mediapipe`, `.task` model file, and licensed human squat MP4 unavailable in sandbox) |
| Playwright Chromium E2E | — | 0 | 0 | — | **BLOCKED** (Node `v18.20.4`; Playwright requires Node 20+) |
| Docker Compose build & restart persistence test | — | 0 | 0 | — | **BLOCKED** (Docker daemon not installed in sandbox) |
