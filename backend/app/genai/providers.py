"""Vendor adapters. Each returns (text, input_tokens, output_tokens); None means not reported."""
import httpx
from app.core.config import Settings

def order(s: Settings) -> list[str]:
    names = [s.ai_primary_provider, *s.ai_fallback_providers.split(",")]
    return list(dict.fromkeys(n.strip() for n in names if n.strip()))

def configured_providers(s: Settings) -> list[str]:
    ready = {"gemini": s.gemini_api_key and s.gemini_model, "groq": s.groq_api_key and s.groq_model,
             "ollama": s.ollama_base_url and s.ollama_model}
    return [n for n in order(s) if ready.get(n)]

async def gemini(s, system, prompt, schema):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=s.gemini_api_key)
    r = await client.aio.models.generate_content(model=s.gemini_model, contents=prompt,
        config=types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json",
                                           max_output_tokens=s.ai_max_output_tokens))
    u = r.usage_metadata
    return r.text, u and u.prompt_token_count, u and u.candidates_token_count

async def groq(s, system, prompt, schema):
    from groq import AsyncGroq
    async with AsyncGroq(api_key=s.groq_api_key, max_retries=0) as client:
        r = await client.chat.completions.create(model=s.groq_model, max_completion_tokens=s.ai_max_output_tokens,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}])
    u = r.usage
    return r.choices[0].message.content, u and u.prompt_tokens, u and u.completion_tokens

async def ollama(s, system, prompt, schema):
    async with httpx.AsyncClient(timeout=s.ai_timeout_seconds) as client:
        r = await client.post(f"{s.ollama_base_url}/api/generate", json=dict(model=s.ollama_model, system=system,
            prompt=prompt, format=schema, stream=False, options={"num_predict": s.ai_max_output_tokens}))
    r.raise_for_status()
    b = r.json()
    return b["response"], b.get("prompt_eval_count"), b.get("eval_count")

PROVIDERS = {"gemini": gemini, "groq": groq, "ollama": ollama}
