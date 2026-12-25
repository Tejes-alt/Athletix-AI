import asyncio, hashlib, io, json, logging, re, sqlite3
from contextlib import closing
from html.parser import HTMLParser
from datetime import date, datetime, timezone
import httpx
from app.core.config import get_settings
log = logging.getLogger(__name__)
MAX_BYTES = 10_000_000

async def embed(texts, kind):
    s = get_settings()
    prefix = f"search_{kind}: " if "nomic" in s.embedding_model else ""
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{s.ollama_base_url}/api/embed", json={"model": s.embedding_model, "input": [prefix + t for t in texts]})
        r.raise_for_status()
    return r.json()["embeddings"]

async def cached_embed(texts):
    """Document embeddings, cached by model + text. A broken cache only costs a re-embed."""
    s = get_settings()
    keys = [hashlib.sha256(f"{s.embedding_model}\0{t}".encode()).hexdigest() for t in texts]
    found = {}
    try:
        with closing(sqlite3.connect(s.embedding_cache_path)) as db, db:
            db.execute("create table if not exists e(k text primary key, v text)")
            for key in keys:
                row = db.execute("select v from e where k=?", (key,)).fetchone()
                if row: found[key] = json.loads(row[0])
    except (sqlite3.Error, ValueError): log.warning("Embedding cache read failed")
    missing = {k: t for k, t in zip(keys, texts) if k not in found}
    if missing:
        vectors = await embed(list(missing.values()), "document")
        if len(vectors) != len(missing): raise ValueError("Embedding count mismatch")
        new = dict(zip(missing, vectors)); found.update(new)
        try:
            with closing(sqlite3.connect(s.embedding_cache_path)) as db, db:
                db.executemany("insert or replace into e values(?,?)", [(k, json.dumps(v)) for k, v in new.items()])
        except sqlite3.Error: log.warning("Embedding cache write failed")
    return [found[k] for k in keys]

class _Text(HTMLParser):
    SKIP = {"script", "style", "nav", "aside", "footer", "form", "noscript", "iframe", "svg", "template"}
    def __init__(self):
        super().__init__(); self.skip = []; self.sections = [""]
    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP: self.skip.append(tag)
        elif not self.skip and re.fullmatch("h[1-6]", tag): self.sections.append("")
        elif tag in ("p", "li", "br", "div", "tr"): self.sections[-1] += " "
    def handle_endtag(self, tag):
        if tag in self.skip: del self.skip[len(self.skip) - 1 - self.skip[::-1].index(tag):]
        elif re.fullmatch("h[1-6]", tag): self.sections[-1] += ". "
    def handle_data(self, data):
        if not self.skip: self.sections[-1] += data

def collection(client=None):
    import chromadb
    from urllib.parse import urlparse
    s = get_settings()
    if client is None:
        u = urlparse(s.chroma_url)
        client = chromadb.HttpClient(host=u.hostname, port=u.port or 8000, ssl=u.scheme == "https")
    # one collection per embedding model, so vectors never mix
    name = "kb_" + hashlib.sha256(s.embedding_model.encode()).hexdigest()[:12]
    return client.get_or_create_collection(name, metadata={"hnsw:space": "cosine"}, embedding_function=None)

def root_of(m):
    return m.get("root") or m.get("replaces") or m["doc"]

def family(col, root):
    """Every chunk of every version of one document."""
    got = col.get(include=["metadatas"])
    return [(i, m) for i, m in zip(got["ids"], got["metadatas"]) if root_of(m) == root]

def mark(col, rows, verified, status):
    if rows: col.update(ids=[i for i, _ in rows], metadatas=[{**m, "verified": verified, "review_status": status} for _, m in rows])

def review(col, doc, approve, reviewer):
    got = col.get(where={"doc": doc}, include=["metadatas"])
    if not got["ids"]: return False
    stamp = dict(verified=approve, review_status="approved" if approve else "rejected",
                 reviewer=reviewer, reviewed_at=datetime.now(timezone.utc).isoformat())
    was_active = got["metadatas"][0].get("review_status") == "approved"
    col.update(ids=got["ids"], metadatas=[{**m, **stamp} for m in got["metadatas"]])
    others = [(i, m) for i, m in family(col, root_of(got["metadatas"][0])) if m["doc"] != doc]
    if approve:  # one active version per document
        mark(col, [r for r in others if r[1].get("review_status") == "approved"], False, "superseded")
    elif was_active:  # withdrawing the active version restores the newest one it superseded
        old = [r for r in others if r[1].get("review_status") == "superseded"]
        if old:
            best = max(old, key=lambda r: r[1].get("version", 1))[1]["doc"]
            mark(col, [r for r in old if r[1]["doc"] == best], True, "approved")
    return True

def pages(filename, raw):
    if len(raw) > MAX_BYTES: raise ValueError("File too large")
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext == "pdf":
        from pypdf import PdfReader
        try: out = [(i, p.extract_text() or "") for i, p in enumerate(PdfReader(io.BytesIO(raw)).pages, 1)]
        except Exception as e: raise ValueError("Unreadable PDF") from e
    elif ext in ("txt", "md"): out = [(0, raw.decode("utf-8"))]
    elif ext in ("html", "htm"):
        parser = _Text(); parser.feed(raw.decode("utf-8", errors="replace")); parser.close()
        out = [(0, t) for t in parser.sections]
    else: raise ValueError("Only PDF, TXT, Markdown and HTML are supported")
    out = [(n, " ".join(t.split())) for n, t in out if t.strip()]
    if not out: raise ValueError("No extractable text")
    return out

def chunks(text, size=1200, overlap=200):
    """Pack whole sentences; only a sentence longer than a chunk is cut."""
    parts = [p[i:i + size] for p in re.split(r"(?<=[.!?])\s+", text) for i in range(0, len(p), size)]
    out, cur = [], []
    for part in parts:
        if cur and len(" ".join(cur + [part])) > size:
            out.append(" ".join(cur))
            tail = []
            for old in reversed(cur):
                if len(" ".join([old] + tail)) > overlap or len(" ".join([old] + tail + [part])) > size: break
                tail.insert(0, old)
            cur = tail
        cur.append(part)
    return out + [" ".join(cur)] if cur else out

async def ingest(filename, raw, meta, col=None, replaces=""):
    col = col or await asyncio.to_thread(collection)
    doc = hashlib.sha256(raw).hexdigest()[:24]
    if (await asyncio.to_thread(col.get, where={"doc": doc}, limit=1))["ids"]:
        return dict(doc=doc, duplicate=True, chunks=0)
    version, root = 1, doc
    if replaces:
        old = (await asyncio.to_thread(col.get, where={"doc": replaces}, limit=1, include=["metadatas"]))["metadatas"]
        if not old: raise ValueError("Document to replace was not found")
        root = root_of(old[0])
        version = max(m.get("version", 1) for _, m in await asyncio.to_thread(family, col, root)) + 1
    meta = {**meta, "version": version, "replaces": replaces, "root": root,
            "uploaded_at": datetime.now(timezone.utc).isoformat()}
    s = get_settings()
    items = [(n, c) for n, t in pages(filename, raw) for c in chunks(t, s.chunk_size, s.chunk_overlap)]
    vectors = []
    for i in range(0, len(items), 32):
        vectors += await cached_embed([c for _, c in items[i:i + 32]])
    await asyncio.to_thread(col.add, ids=[f"{doc}:{i}" for i in range(len(items))], embeddings=vectors,
        documents=[c for _, c in items],
        metadatas=[{**meta, "doc": doc, "page": n, "added": date.today().isoformat()} for n, _ in items])
    return dict(doc=doc, duplicate=False, chunks=len(items))

async def retrieve(query, col=None):
    """Verified sources only. Any failure means no sources, never a failed chat."""
    s = get_settings()
    try:
        col = col or await asyncio.to_thread(collection)
        r = await asyncio.to_thread(col.query, query_embeddings=await embed([query], "query"),
            n_results=s.retrieval_count, where={"verified": True})
    except Exception as e:
        log.warning("Retrieval unavailable: %s", type(e).__name__)
        return []
    found = [(t, m) for t, m, d in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]) if d <= s.retrieval_max_distance]
    found = list({t: (t, m) for t, m in reversed(found)}.values())[::-1]  # drop duplicate passages
    return [dict({k: m.get(k, "") for k in ("title", "author", "published", "doi", "url", "page")}, id=f"S{i}", text=t, reference=f"[S{i}] {m['author']}, {m['title']}"
            + (f", p. {m['page']}" if m["page"] else "") + f". {m['url']}") for i, (t, m) in enumerate(found, 1)]

def cite(out, sources):
    from app.services.evidence import check
    check(out, sources)
