"""Real embedded Chroma and SQLite cache; only the Ollama call is stubbed."""
import asyncio, chromadb, pytest
from app.core.config import Settings, get_settings
from app.rag import kb

META = dict(title="T", author="A", url="test://x", topic="squat", verified=False, is_shared=True)

@pytest.fixture
def calls(tmp_path, monkeypatch):
    seen = []
    async def fake(texts, kind): seen.extend(texts); return [[1.0, 0.0] for _ in texts]
    monkeypatch.setattr(kb, "embed", fake)
    monkeypatch.setattr(get_settings(), "embedding_cache_path", str(tmp_path / "c.db"))
    return seen

def test_html_strips_noise():
    text = str(kb.pages("a.html", b"<nav>menu</nav><h1>Depth</h1><p>Hips<script>bad()</script> low<div>"))
    assert "Depth" in text and "Hips" in text and "menu" not in text and "bad" not in text

def test_chunks_keep_sentences_and_config_validates():
    assert all(c.endswith(".") and len(c) <= 200 for c in kb.chunks("Knees track toes. " * 60, 200, 50))
    with pytest.raises(ValueError): Settings(chunk_size=300, chunk_overlap=300)

def test_cache_is_per_model(calls, monkeypatch):
    for _ in range(2): asyncio.run(kb.cached_embed(["x"]))
    assert len(calls) == 1
    monkeypatch.setattr(get_settings(), "embedding_model", "other")
    asyncio.run(kb.cached_embed(["x"]))
    assert len(calls) == 2

def test_replacement_is_safe(calls, tmp_path):
    col = kb.collection(chromadb.PersistentClient(str(tmp_path / "db")))
    old = asyncio.run(kb.ingest("a.txt", b"old advice", META, col))["doc"]
    kb.review(col, old, True, "r")
    with pytest.raises(ValueError): asyncio.run(kb.ingest("b.pdf", b"broken", META, col, old))
    new = asyncio.run(kb.ingest("b.txt", b"new advice", META, col, old))["doc"]
    assert [s["text"] for s in asyncio.run(kb.retrieve("q", col))] == ["old advice"]
    kb.review(col, new, True, "r")
    assert [s["text"] for s in asyncio.run(kb.retrieve("q", col))] == ["new advice"]

def test_version_history_edges(calls, tmp_path):
    col = kb.collection(chromadb.PersistentClient(str(tmp_path / "db")))
    def add(text, old=""): return asyncio.run(kb.ingest("a.txt", text, META, col, old))["doc"]
    def live(): return [s["text"] for s in asyncio.run(kb.retrieve("q", col))]
    v1 = add(b"one"); kb.review(col, v1, True, "r")
    v2 = add(b"two", v1); kb.review(col, v2, False, "r")
    assert live() == ["one"]  # rejected replacement
    v3 = add(b"three", v1); kb.review(col, v3, True, "r")
    v4 = add(b"four", v3); kb.review(col, v4, True, "r")
    assert live() == ["four"]
    assert {m["version"] for _, m in kb.family(col, v1)} == {1, 2, 3, 4}
    col.delete(where={"doc": v1})  # deleting an old version keeps the active one and the history
    assert live() == ["four"] and len(kb.family(col, v1)) == 3
    kb.review(col, v4, False, "r")  # withdrawing the active one restores its predecessor
    assert live() == ["three"]
