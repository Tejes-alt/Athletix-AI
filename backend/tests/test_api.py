from fastapi.testclient import TestClient
from app.core.config import Settings
from app.genai.providers import configured_providers
from app.main import app

client = TestClient(app)


def test_health_degrades_without_crashing():
    body = client.get("/health").json()
    assert body["status"] in {"ok", "degraded"}
    assert set(body["services"]) == {"mongodb", "chromadb"}


def test_sports():
    body = client.get("/api/v1/sports").json()
    assert len(body) == 6
    assert [s["slug"] for s in body if s["analysis_available"]] == ["fitness"]


def test_development_athlete():
    assert client.get("/api/v1/athletes/me").json()["mode"] == "development"


def test_only_configured_providers():
    s = Settings(_env_file=None, groq_api_key="x", groq_model="m", gemini_api_key="", ollama_model="")
    assert configured_providers(s) == ["groq"]
