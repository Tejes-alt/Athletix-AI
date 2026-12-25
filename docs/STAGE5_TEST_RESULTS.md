# ATHLETIX AI — Stage 5 Test Results Report

Date: 2026-12-25  
Environment: Linux VM, Python 3.11.2, OpenCV 4.11.0, NumPy 2.1.3, ChromaDB 1.5.9, Node v18.20.4, npm 9.2.0  
Unavailable in this sandbox: `mediapipe` Python package + `.task` model file, legally licensed human squat test videos, MongoDB daemon (`mongod`), Docker daemon, Node.js 20+ (required by `@playwright/test@1.63.0`).

## Executed Commands & Actual Results

| Check | Command | Result | Status |
|---|---|---|---|
| Python compilation | `python3 -m compileall -q app tests` | Exit 0 (`COMPILEALL: PASS`) | **PASS** |
| Stage 5 async worker & validation suite | `python3 -m pytest tests/test_stage5_biomechanics.py -v` | `2 passed, 1 warning in 1.42s` | **PASS** |
| Full Stage 1–5 backend regression suite (live ChromaDB) | `CHROMA_URL=http://127.0.0.1:8001 python3 -m pytest -q --tb=short` | `232 passed, 51 skipped, 4 warnings in 44.57s` | **PASS** (51 skipped require live MongoDB/Ollama) |
| Frontend unit tests | `npm test && node --test tests/training.test.mjs` | `5/5 passed` (3 markdown + 2 training) | **PASS** |
| Frontend production build | `npm run build` (`tsc --noEmit && vite build`) | `1785 modules transformed`, exit 0 (`4.39s`) | **PASS** |
| Real MediaPipe human-video pose tests | Requires `mediapipe` + `pose_landmarker_full.task` + licensed human squat MP4 | Not executed — `mediapipe` not installed and no licensed human video dataset present in sandbox | **BLOCKED** |
| Playwright Chromium E2E | `npm run test:ui && npm run test:e2e` | Node `v18.20.4`; `@playwright/test@1.63.0` requires Node.js 20+ | **BLOCKED** |
| Docker Compose build & health checks | `docker compose up --build -d` | Docker daemon not installed in sandbox | **BLOCKED** |
