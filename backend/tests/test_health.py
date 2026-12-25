"""Mocked HTTP: not a real-provider test."""
import asyncio, httpx, pytest
from app.core.config import Settings
from app.genai.health import check

@pytest.mark.parametrize("code,want", [(200, "available"), (401, "authentication_failed"), (404, "model_unavailable"), (429, "rate_limited"), (500, "provider_unavailable")])
def test_groq_status(code, want):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(code))) as c:
            return await check(Settings(groq_api_key="x", groq_model="m"), "groq", c)
    assert asyncio.run(run()) == want
