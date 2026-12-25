"""REAL calls to each configured provider (may use quota). Run from backend/: python -m scripts.smoke_providers

Exit 0 only if every configured provider passed. Keys and raw error text are never printed.
"""
import asyncio, json, sys
import httpx
from app.core.config import get_settings
from app.genai.health import check
from app.genai.model_router import classify
from app.genai.providers import PROVIDERS, configured_providers
from app.schemas.coach import CoachingFeedback

ALL = ("gemini", "groq", "ollama")

async def main() -> int:
    s = get_settings()
    # Test every provider that has settings, even one left out of the fallback order.
    names = configured_providers(s.model_copy(update={"ai_primary_provider": ALL[0], "ai_fallback_providers": ",".join(ALL[1:])}))
    for n in ALL:
        if n not in names: print(f"SKIP {n}: not configured")
    if not names:
        print("No provider configured; nothing was tested.")
        return 1
    schema, failed = CoachingFeedback.model_json_schema(), 0
    system = f"Reply with only JSON matching this schema: {json.dumps(schema)}"
    for n in names:
        model = getattr(s, f"{n}_model")
        try:
            async with httpx.AsyncClient(timeout=s.ai_timeout_seconds) as client:
                status = await check(s, n, client)
            if status != "available":
                failed += 1
                print(f"FAIL {n} model={model} health={status}")
                continue
            text, i, o = await asyncio.wait_for(PROVIDERS[n](s, system, "Give one short warm-up tip.", schema), s.ai_timeout_seconds)
            CoachingFeedback.model_validate_json((text or "").strip().removeprefix("```json").removesuffix("```"))
            shown = lambda v: "not reported" if v is None else v
            print(f"PASS {n} model={model} health=available structured_output=valid input_tokens={shown(i)} output_tokens={shown(o)}")
        except Exception as e:
            failed += 1
            print(f"FAIL {n} model={model} error={classify(e)}")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
