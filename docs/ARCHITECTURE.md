# Architecture

    React (Vite; nginx in Docker) -> FastAPI: api -> services -> repositories -> MongoDB
                                                   services -> genai.model_router -> Gemini | Groq | Ollama
                                     vision + biomechanics (squat photo)
                                     ChromaDB: heartbeat only

- `prompts`: versioned system prompts. User and stored data go in an escaped `<data>` block, separate from instructions.
- `genai`: adapters, router (retries invalid responses only, then falls back), schema checks, health (60 s cache per configuration).
- `safety`: warnings from the user's message; rejects model output that leaks keys or prompt lines, or advises some dangerous practices.
- `rag` and `training` are empty packages.
- Escaping and prompt rules reduce prompt injection; they cannot guarantee a model ignores hostile text.
