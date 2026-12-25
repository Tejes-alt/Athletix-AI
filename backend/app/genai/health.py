"""Metadata-only provider checks (no generation), cached for 60 s."""
import time
from datetime import datetime, timezone
import httpx
from app.genai.providers import configured_providers, order

CACHE: dict = {}
CODES = {401: "authentication_failed", 403: "authentication_failed", 404: "model_unavailable", 429: "rate_limited"}

async def check(s, name, client):
    model = getattr(s, f"{name}_model")
    try:
        if name == "gemini":
            r = await client.get(f"https://generativelanguage.googleapis.com/v1beta/models/{model.removeprefix('models/')}",
                                 headers={"x-goog-api-key": s.gemini_api_key})
        elif name == "groq":
            r = await client.get(f"https://api.groq.com/openai/v1/models/{model}",
                                 headers={"Authorization": f"Bearer {s.groq_api_key}"})
        else:
            r = await client.get(f"{s.ollama_base_url}/api/tags")
        if r.status_code == 400 and "API_KEY_INVALID" in r.text: return "authentication_failed"
        if not r.is_success: return CODES.get(r.status_code, "provider_unavailable")
        if name == "ollama":
            names = {m["name"] for m in r.json()["models"]}
            if model not in names and f"{model}:latest" not in names: return "model_unavailable"
        return "available"
    except httpx.TimeoutException: return "timeout"
    except Exception: return "provider_unavailable"

async def statuses(s):
    ready, out = configured_providers(s), []
    async with httpx.AsyncClient(timeout=4) as client:
        for n in order(s):
            if n not in ("gemini", "groq", "ollama"): continue
            model = getattr(s, f"{n}_model") or None
            status, at = "not_configured", None
            if n in ready:
                key = (n, model, hash((s.gemini_api_key, s.groq_api_key, s.ollama_base_url)))
                hit = CACHE.get(key)
                if not hit or time.monotonic() - hit[0] > 60:
                    hit = CACHE[key] = (time.monotonic(), await check(s, n, client), datetime.now(timezone.utc))
                _, status, at = hit
            out.append(dict(provider=n, configured=n in ready, model=model, status=status, checked_at=at,
                            error=None if status in ("available", "not_configured") else status))
    return out
