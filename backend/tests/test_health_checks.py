"""Provider health with mocked HTTP. Not a real-provider test."""
import asyncio
from types import SimpleNamespace
import httpx, pytest
from app.core.config import Settings
from app.genai import health

def settings(**kw):
    base = dict(gemini_api_key="gk", gemini_model="models/gem-x", groq_api_key="qk", groq_model="vendor/llama-x",
                ollama_model="tiny", ai_primary_provider="gemini", ai_fallback_providers="groq,ollama")
    return Settings(_env_file=None, **(base | kw))

def run_check(name, handler, s=None):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await health.check(s or settings(), name, c)
    return asyncio.run(go())

TAGS = {"models": [{"name": "tiny:latest"}]}

@pytest.mark.parametrize("name,response,want", [
    ("gemini", httpx.Response(200), "available"),
    ("gemini", httpx.Response(400, text="API_KEY_INVALID"), "authentication_failed"),
    ("gemini", httpx.Response(403), "authentication_failed"),
    ("gemini", httpx.Response(404), "model_unavailable"),
    ("groq", httpx.Response(200), "available"),
    ("groq", httpx.Response(401), "authentication_failed"),
    ("groq", httpx.Response(404), "model_unavailable"),
    ("ollama", httpx.Response(200, json=TAGS), "available"),
    ("ollama", httpx.Response(200, json={"models": []}), "model_unavailable"),
    ("ollama", httpx.Response(200, text="not json"), "provider_unavailable"),
])
def test_status(name, response, want):
    assert run_check(name, lambda r: response) == want

def test_model_identifiers_are_not_rewritten():
    seen = []
    def handler(r):
        seen.append(r.url.path)
        return httpx.Response(200)
    run_check("gemini", handler)
    run_check("groq", handler)
    assert seen == ["/v1beta/models/gem-x", "/openai/v1/models/vendor/llama-x"]

@pytest.mark.parametrize("name,error,want", [
    ("ollama", httpx.ConnectError, "provider_unavailable"),
    ("gemini", httpx.ReadTimeout, "timeout"),
    ("groq", httpx.ConnectTimeout, "timeout"),
    ("ollama", httpx.ReadTimeout, "timeout"),
])
def test_transport_errors(name, error, want):
    def handler(r): raise error("boom", request=r)
    assert run_check(name, handler) == want

@pytest.fixture
def cached(monkeypatch):
    """statuses() with a controllable clock and a counting check()."""
    health.CACHE.clear()
    state = {"now": 1000.0, "calls": 0}
    async def fake(s, name, client):
        state["calls"] += 1
        return "available"
    monkeypatch.setattr(health, "check", fake)
    # Replace only health's clock; the event loop keeps the real one.
    monkeypatch.setattr(health, "time", SimpleNamespace(monotonic=lambda: state["now"]))
    yield state
    health.CACHE.clear()

ONLY_GROQ = dict(ai_primary_provider="groq", ai_fallback_providers="")

def statuses(**kw):
    return asyncio.run(health.statuses(settings(**(ONLY_GROQ | kw))))

def test_cache_expires(cached):
    statuses(); cached["now"] += 59; statuses()
    assert cached["calls"] == 1
    cached["now"] += 2; statuses()
    assert cached["calls"] == 2

@pytest.mark.parametrize("change", [{"groq_model": "other"}, {"groq_api_key": "new-key"}])
def test_configuration_change_invalidates(cached, change):
    statuses(); statuses(**change)
    assert cached["calls"] == 2

def test_missing_key_is_not_configured(cached):
    out = statuses(groq_api_key="")
    assert out[0]["status"] == "not_configured" and cached["calls"] == 0

def test_no_credentials_in_output(cached):
    assert "qk" not in str(statuses())
