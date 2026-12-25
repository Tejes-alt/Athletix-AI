import asyncio, uuid, chromadb, pytest
from app.core.config import get_settings
from app.rag import kb
from app.schemas.coach import CoachingFeedback
from app.services import evidence

def test_failed_indexing_leaves_no_vectors(tmp_path, monkeypatch):
    async def embed(texts, kind): return [[1.0, 0.0] for _ in texts]
    monkeypatch.setattr(kb, "embed", embed)
    monkeypatch.setattr(get_settings(), "embedding_cache_path", str(tmp_path / "c.db"))
    col = chromadb.EphemeralClient().create_collection(uuid.uuid4().hex, embedding_function=None)
    async def step(stage, **_):
        if stage == "verifying": raise RuntimeError("boom")
    with pytest.raises(RuntimeError):
        asyncio.run(kb.ingest("a.txt", b"Knees track toes.", {"title": "T", "is_shared": True}, col, step=step))
    assert col.get()["ids"] == []

def test_truncated_doi_is_rejected():
    src = [{"id": "S1", "doi": "10.1000/abc123", "url": "https://doi.org/10.1000/abc123", "reference": "[S1] r"}]
    evidence.check(CoachingFeedback(summary="See 10.1000/abc123 [S1]."), src)
    with pytest.raises(ValueError):
        evidence.check(CoachingFeedback(summary="See 10.1000/abc [S1]."), src)
