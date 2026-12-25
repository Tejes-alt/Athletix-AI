"""All providers are mocked: no real API calls."""
import asyncio, json
import pytest
from app.core.config import Settings
from app.genai import model_router as m
from app.genai.structured_output import parse

GOOD = json.dumps(dict(summary="Knee 90°", measured_observations=[], positives=[], improvements=[], angle_explanations=[],
                       exercises=[], coaching_cues=[], limitations=["2D"], safety_notes=["Stop if painful"]))

class Fail(Exception):
    def __init__(self, code): self.status_code = code

def run(monkeypatch, first):
    async def bad(*a):
        if isinstance(first, Exception): raise first
        return first, 1, 1
    async def ok(*a): return GOOD, 5, 7
    async def record(row): pass
    monkeypatch.setitem(m.PROVIDERS, "gemini", bad)
    monkeypatch.setitem(m.PROVIDERS, "groq", ok)
    s = Settings(_env_file=None, gemini_api_key="x", gemini_model="a", groq_api_key="x", groq_model="b", ollama_model="")
    return asyncio.run(m.generate(s, "", "", {}, lambda t: parse(t, {"left_knee": 90.2}), record))[1]

@pytest.mark.parametrize("first,error", [(Fail(401), "authentication"), (Fail(429), "rate_limit"),
    (TimeoutError(), "timeout"), ("nonsense", "invalid_response"), (GOOD.replace("90", "45"), "invalid_response")])
def test_fallback(monkeypatch, first, error):
    meta = run(monkeypatch, first)
    assert meta["provider"] == "groq" and meta["failed_attempts"][0]["error"] == error
