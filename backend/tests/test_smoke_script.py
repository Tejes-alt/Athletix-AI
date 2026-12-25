"""The smoke script itself, with mocked providers."""
import asyncio, json
import pytest
from app.core.config import Settings
from scripts import smoke_providers as smoke

KEY = "secret-key-abcdef"

@pytest.fixture
def setup(monkeypatch):
    def apply(reply, health="available", **kw):
        s = Settings(_env_file=None, **(dict(groq_api_key=KEY, groq_model="m", gemini_api_key="", ollama_model="") | kw))
        async def check(*a): return health
        async def fake(*a):
            if isinstance(reply, Exception): raise reply
            return reply, 3, None
        monkeypatch.setattr(smoke, "get_settings", lambda: s)
        monkeypatch.setattr(smoke, "check", check)
        monkeypatch.setitem(smoke.PROVIDERS, "groq", fake)
        return asyncio.run(smoke.main())
    return apply

def test_pass(setup, capsys):
    assert setup(json.dumps({"summary": "ok"})) == 0
    out = capsys.readouterr().out
    assert "PASS groq model=m" in out and "input_tokens=3 output_tokens=not reported" in out and KEY not in out

@pytest.mark.parametrize("reply,health", [("nonsense", "available"), (Exception(KEY), "available"),
                                          ("{}", "authentication_failed")])
def test_failure_exits_nonzero_without_secrets(setup, capsys, reply, health):
    assert setup(reply, health) == 1
    assert KEY not in capsys.readouterr().out

def test_nothing_configured(setup):
    assert setup("", groq_api_key="") == 1
