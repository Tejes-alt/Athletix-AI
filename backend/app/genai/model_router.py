import asyncio, logging, time, uuid
from app.genai.providers import PROVIDERS, configured_providers


class AllProvidersFailed(Exception):
    def __init__(self, attempts):
        super().__init__("All AI providers failed" if attempts else "No AI provider is configured")
        self.attempts = attempts


def classify(e):
    code = getattr(e, "status_code", None) or getattr(e, "code", None) or getattr(getattr(e, "response", None), "status_code", None)
    if code in (401, 403) or "API_KEY_INVALID" in str(e):
        return "authentication"
    if code == 404:
        return "model_not_found"
    if code == 429:
        return "rate_limit"
    if isinstance(e, TimeoutError) or "Timeout" in type(e).__name__:
        return "timeout"
    if isinstance(e, (ValueError, KeyError, IndexError, TypeError)):
        return "invalid_response"
    return "unavailable"


async def generate(s, system, prompt, schema, parse, record, category: str = "chat"):
    """Try providers in configured order. Only invalid responses are retried."""
    attempts = []
    for name in configured_providers(s):
        model = getattr(s, f"{name}_model")
        for retry_idx in range(1 + max(0, min(s.ai_max_retries, 3))):
            start, tokens, status = time.monotonic(), (None, None), "ok"
            req_id = str(uuid.uuid4())
            try:
                text, *tokens = await asyncio.wait_for(PROVIDERS[name](s, system, prompt, schema), s.ai_timeout_seconds)
                result = parse(text)
            except Exception as e:
                status = classify(e)
            try:
                await record(dict(
                    request_id=req_id,
                    category=category,
                    provider=name,
                    model=model,
                    status=status,
                    input_tokens=tokens[0],
                    output_tokens=tokens[1],
                    duration_ms=int((time.monotonic() - start) * 1000),
                    fallback=bool(attempts),
                    retry_count=retry_idx,
                ))
            except Exception:
                logging.getLogger(__name__).warning("Usage not saved")
            if status == "ok":
                return result, dict(provider=name, model=model, failed_attempts=attempts)
            attempts.append(dict(provider=name, error=status))
            if status != "invalid_response":
                break
    raise AllProvidersFailed(attempts)
