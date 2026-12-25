import asyncio, hashlib, io, json, logging, os, re, sqlite3, time, zipfile
from contextlib import closing
from html.parser import HTMLParser
from datetime import date, datetime, timezone
from urllib.parse import urlparse
import httpx
from app.core.config import get_settings

log = logging.getLogger(__name__)
MAX_BYTES = 10_000_000
SUPPORTED_EXTENSIONS = {"pdf", "txt", "md", "html", "htm", "docx"}
DOI_RE = re.compile(r"^10\.\d{4,9}/[^\s\[\]()<>\"']+$")
SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._ -]+")


def sanitize_filename(filename: str) -> str:
    base = os.path.basename((filename or "").replace("\\", "/")).strip()
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip(". ")
    return cleaned[:180] if cleaned else "document"


def validate_doi(doi: str) -> str:
    val = (doi or "").strip()
    if not val:
        return ""
    if not DOI_RE.fullmatch(val):
        raise ValueError("Invalid DOI format (expected e.g. 10.1234/example)")
    return val


def validate_url(url: str) -> str:
    val = (url or "").strip()
    if not val:
        raise ValueError("Source URL or DOI is required")
    if len(val) > 500:
        raise ValueError("Source URL exceeds maximum length")
    if DOI_RE.fullmatch(val) or val.startswith("test://"):
        return val
    parsed = urlparse(val)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Source URL must use http://, https://, or a valid DOI")
    return val


def validate_metadata(meta: dict) -> dict:
    clean = dict(meta)
    for field in ("title", "author", "topic"):
        val = str(clean.get(field, "")).strip()
        if not val:
            raise ValueError(f"{field.capitalize()} is required")
        if len(val) > 300:
            raise ValueError(f"{field.capitalize()} exceeds 300 characters")
        clean[field] = val
    clean["url"] = validate_url(str(clean.get("url", "")))
    clean["doi"] = validate_doi(str(clean.get("doi", "")))
    for opt in ("sport", "source_type", "published"):
        clean[opt] = str(clean.get(opt, "")).strip()[:120]
    return clean


def validate_upload(filename: str, raw: bytes, content_type: str | None = None) -> str:
    """Validate file size, extension, non-emptiness, and magic bytes. Returns sanitized filename."""
    max_bytes = get_settings().ingestion_max_file_bytes
    if not raw:
        raise ValueError("File is empty")
    if len(raw) > max_bytes:
        raise ValueError("File too large")
    safe = sanitize_filename(filename)
    if "." not in safe:
        raise ValueError("File must have an extension (.pdf, .txt, .md, .html, .docx)")
    ext = safe.lower().rsplit(".", 1)[-1]
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError("Only PDF, TXT, DOCX, Markdown and HTML are supported")
    mime = (content_type or "").split(";")[0].strip().lower()
    if ext == "pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file header")
        if mime and mime not in ("application/pdf", "application/octet-stream"):
            raise ValueError("MIME type does not match PDF file")
    elif ext == "docx":
        if not raw.startswith(b"PK\x03\x04"):
            raise ValueError("Invalid DOCX file header")
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise ValueError("Invalid DOCX archive: missing word/document.xml")
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > 50_000_000:
                    raise ValueError("DOCX uncompressed content exceeds safety limit")
        except zipfile.BadZipFile as e:
            raise ValueError("Corrupted DOCX file") from e
        if mime and mime not in (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/zip",
            "application/octet-stream",
        ):
            raise ValueError("MIME type does not match DOCX file")
    elif ext in ("txt", "md", "html", "htm"):
        if b"\x00" in raw[:4096]:
            raise ValueError("Binary content is not allowed in text documents")
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise ValueError("File is not valid UTF-8 text") from e
    return safe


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
                if row:
                    found[key] = json.loads(row[0])
    except (sqlite3.Error, ValueError):
        log.warning("Embedding cache read failed")
    missing = {k: t for k, t in zip(keys, texts) if k not in found}
    if missing:
        vectors = await embed(list(missing.values()), "document")
        if len(vectors) != len(missing):
            raise ValueError("Embedding count mismatch")
        new = dict(zip(missing, vectors))
        found.update(new)
        try:
            with closing(sqlite3.connect(s.embedding_cache_path)) as db, db:
                db.executemany("insert or replace into e values(?,?)", [(k, json.dumps(v)) for k, v in new.items()])
        except sqlite3.Error:
            log.warning("Embedding cache write failed")
    return [found[k] for k in keys]


class _Text(HTMLParser):
    SKIP = {"script", "style", "nav", "aside", "footer", "form", "noscript", "iframe", "svg", "template"}

    def __init__(self):
        super().__init__()
        self.skip = []
        self.sections = [""]

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip.append(tag)
        elif not self.skip and re.fullmatch("h[1-6]", tag):
            self.sections.append("")
        elif tag in ("p", "li", "br", "div", "tr"):
            self.sections[-1] += " "

    def handle_endtag(self, tag):
        if tag in self.skip:
            del self.skip[len(self.skip) - 1 - self.skip[::-1].index(tag):]
        elif re.fullmatch("h[1-6]", tag):
            self.sections[-1] += ". "

    def handle_data(self, data):
        if not self.skip:
            self.sections[-1] += data


def _extract_docx(raw: bytes) -> list[tuple[int, str]]:
    """Extract paragraphs and tables in document order from a DOCX archive."""
    from docx import Document
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        doc = Document(io.BytesIO(raw))
    except Exception as e:
        raise ValueError("Unreadable DOCX") from e

    parts: list[str] = []
    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            text = Paragraph(child, doc).text.strip()
            if text:
                parts.append(text)
        elif isinstance(child, CT_Tbl):
            table = Table(child, doc)
            for row in table.rows:
                cells = [" ".join(c.text.split()) for c in row.cells]
                cells = [c for c in cells if c]
                if cells:
                    parts.append(" | ".join(cells))
    joined = "\n".join(parts)
    return [(0, joined)] if joined.strip() else []


def collection(client=None):
    import chromadb
    s = get_settings()
    if client is None:
        u = urlparse(s.chroma_url)
        client = chromadb.HttpClient(host=u.hostname, port=u.port or 8000, ssl=u.scheme == "https")
    # one collection per embedding model, so vectors never mix
    name = "kb_" + hashlib.sha256(s.embedding_model.encode()).hexdigest()[:12]
    return client.get_or_create_collection(name, metadata={"hnsw:space": "cosine"}, embedding_function=None)


def vector_collections(client=None):
    """Every knowledge collection, including ones created under a previous embedding model."""
    try:
        if client is None:
            u = urlparse(get_settings().chroma_url)
            import chromadb
            client = chromadb.HttpClient(host=u.hostname, port=u.port or 8000, ssl=u.scheme == "https")
        return [client.get_collection(c.name, embedding_function=None)
                for c in client.list_collections() if c.name.startswith("kb_")]
    except Exception as exc:
        if _transient(exc):
            raise VectorStoreUnavailable("ChromaDB is unavailable") from exc
        raise


def ownership(meta: dict) -> dict:
    """Explicit ownership for every chunk. Personal data is never indexed without an owner."""
    owner = str(meta.get("owner_id") or "").strip()
    shared = meta.get("is_shared")
    if owner:
        if shared:
            raise ValueError("A document cannot be both personal and shared")
        return {"owner_id": owner, "is_shared": False, "source_type": meta.get("source_type") or "personal_document"}
    # uploaded_by is only ever set by the administrator upload route (jobs queued before this release).
    admin_job = shared is None and bool(meta.get("uploaded_by"))
    if meta.get("source_type") == "personal_document" or not (shared is True or admin_job):
        raise ValueError("Ownership is required: provide owner_id, or explicitly mark the document is_shared")
    return {"is_shared": True, "source_type": meta.get("source_type") or "knowledge_base"}


def document_id(raw: bytes, owner: str = "") -> str:
    """Content hash, scoped per owner so identical personal files never share (or block) one record."""
    return hashlib.sha256((f"{owner}\0".encode() if owner else b"") + raw).hexdigest()[:24]


def root_of(m):
    return m.get("root") or m.get("replaces") or m["doc"]


def family(col, root):
    """Every chunk of every version of one document."""
    got = col.get(include=["metadatas"])
    return [(i, m) for i, m in zip(got["ids"], got["metadatas"]) if root_of(m) == root]


def mark(col, rows, verified, status):
    if rows:
        col.update(ids=[i for i, _ in rows], metadatas=[{**m, "verified": verified, "review_status": status} for _, m in rows])


def review(col, doc, approve, reviewer):
    got = col.get(where={"doc": doc}, include=["metadatas"])
    if not got["ids"]:
        return False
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
    max_bytes = get_settings().ingestion_max_file_bytes
    if not raw:
        raise ValueError("File is empty")
    if len(raw) > max_bytes:
        raise ValueError("File too large")
    safe = sanitize_filename(filename)
    ext = safe.lower().rsplit(".", 1)[-1] if "." in safe else ""
    if ext == "pdf":
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file header")
        from pypdf import PdfReader
        try:
            out = [(i, p.extract_text() or "") for i, p in enumerate(PdfReader(io.BytesIO(raw)).pages, 1)]
        except Exception as e:
            raise ValueError("Unreadable PDF") from e
    elif ext == "docx":
        if not raw.startswith(b"PK\x03\x04"):
            raise ValueError("Invalid DOCX file header")
        out = _extract_docx(raw)
    elif ext in ("txt", "md"):
        if b"\x00" in raw[:4096]:
            raise ValueError("Binary content is not allowed in text documents")
        out = [(0, raw.decode("utf-8"))]
    elif ext in ("html", "htm"):
        parser = _Text()
        parser.feed(raw.decode("utf-8", errors="replace"))
        parser.close()
        out = [(0, t) for t in parser.sections]
    else:
        raise ValueError("Only PDF, TXT, DOCX, Markdown and HTML are supported")
    out = [(n, " ".join(t.split())) for n, t in out if t.strip()]
    if not out:
        raise ValueError("No extractable text")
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
                if len(" ".join([old] + tail)) > overlap or len(" ".join([old] + tail + [part])) > size:
                    break
                tail.insert(0, old)
            cur = tail
        cur.append(part)
    return out + [" ".join(cur)] if cur else out


async def ingest(filename, raw, meta, col=None, replaces="", step=None):
    async def at(stage, **counts):
        if step:
            await step(stage, **counts)

    await at("validating", progress=5)
    col = col or await asyncio.to_thread(collection)
    scope = ownership(meta)
    owner = scope.get("owner_id", "")
    checksum = hashlib.sha256(raw).hexdigest()
    doc = document_id(raw, owner)
    if (await asyncio.to_thread(col.get, where={"doc": doc}, limit=1))["ids"]:
        return dict(doc=doc, duplicate=True, chunks=0)
    version, root = 1, doc
    if replaces:
        old = (await asyncio.to_thread(col.get, where={"doc": replaces}, limit=1, include=["metadatas"]))["metadatas"]
        if not old or old[0].get("owner_id", "") != owner:
            raise ValueError("Document to replace was not found")
        root = root_of(old[0])
        version = max(m.get("version", 1) for _, m in await asyncio.to_thread(family, col, root)) + 1
    meta = {**{k: v for k, v in meta.items() if k != "owner_id"}, **scope, "document_id": doc, "checksum": checksum, "version": version, "replaces": replaces, "root": root,
            "uploaded_at": datetime.now(timezone.utc).isoformat()}
    s = get_settings()
    await at("extracting", progress=15)
    text = await asyncio.to_thread(pages, filename, raw)
    await at("chunking", progress=25)
    items = [(n, c) for n, t in text for c in chunks(t, s.chunk_size, s.chunk_overlap)]
    total = len(items)
    vectors = []
    for i in range(0, total, 32):
        pct = 25 + int((i / max(total, 1)) * 55)
        await at("embedding", expected_chunks=total, total_chunks=total, chunks=i, processed_chunks=i, progress=pct)
        batch = [c for _, c in items[i:i + 32]]
        # personal text is never written to the on-disk embedding cache, which has no per-owner deletion
        vectors += await (embed(batch, "document") if owner else cached_embed(batch))
    await at("indexing", expected_chunks=total, total_chunks=total, chunks=total, processed_chunks=total, progress=85)
    try:
        # Use upsert for idempotency on retry/recovery after partial failures
        ids = [f"{doc}:{i}" for i in range(total)]
        docs_text = [c for _, c in items]
        metas = [{**meta, "doc": doc, "page": n, "added": date.today().isoformat()} for n, _ in items]
        if hasattr(col, "upsert"):
            await asyncio.to_thread(col.upsert, ids=ids, embeddings=vectors, documents=docs_text, metadatas=metas)
        else:
            await asyncio.to_thread(col.add, ids=ids, embeddings=vectors, documents=docs_text, metadatas=metas)
        await at("verifying", progress=95)
        if len((await asyncio.to_thread(col.get, where={"doc": doc}))["ids"]) != total:
            raise RuntimeError("Indexed chunk count mismatch")
    except BaseException:  # a failed ingestion must leave nothing behind to approve
        try:
            col.delete(where={"doc": doc})
        except Exception:
            log.warning("Cleanup failed for %s", doc)
        raise
    return dict(doc=doc, duplicate=False, chunks=total)


def visibility(viewer: str | None) -> dict:
    """Approved shared chunks, plus the viewer's own. Missing ownership metadata grants nothing."""
    shared = {"is_shared": True}
    scope = {"$or": [shared, {"owner_id": viewer}]} if viewer else shared
    return {"$and": [{"verified": True}, scope]}


async def retrieve(query, col=None, viewer: str | None = None):
    """Verified sources only. Any failure means no sources, never a failed chat."""
    s = get_settings()
    try:
        col = col or await asyncio.to_thread(collection)
        r = await asyncio.to_thread(col.query, query_embeddings=await embed([query], "query"),
                                    n_results=s.retrieval_count, where=visibility(viewer))
    except Exception as e:
        log.warning("Retrieval unavailable: %s", type(e).__name__)
        return []
    found = [(t, m) for t, m, d in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]) if d <= s.retrieval_max_distance]
    found = list({t: (t, m) for t, m in reversed(found)}.values())[::-1]  # drop duplicate passages
    return [dict({k: m.get(k, "") for k in ("title", "author", "published", "doi", "url", "page")}, id=f"S{i}", text=t,
                 reference=f"[S{i}] {m['author']}, {m['title']}" + (f", p. {m['page']}" if m["page"] else "") + f". {m['url']}")
            for i, (t, m) in enumerate(found, 1)]


def cite(out, sources):
    from app.services.evidence import check
    check(out, sources)


class VectorStoreUnavailable(RuntimeError):
    """Transient ChromaDB failure; the caller must retry later."""


def _transient(exc: Exception) -> bool:
    return (isinstance(exc, (ConnectionError, TimeoutError, httpx.TransportError))
            or type(exc).__name__ == "InternalError" or "Could not connect" in str(exc))


def delete_user_vectors(user_id: str, col=None, batch: int = 500, attempts: int = 3) -> int:
    """Delete and verify every vector owned by user_id. Shared and other users' vectors never match.

    Raises on any failure, so a caller can never mistake an incomplete cleanup for success.
    """
    if not user_id or not str(user_id).strip():
        return 0
    where = {"owner_id": user_id}
    deleted = 0
    for attempt in range(1, attempts + 1):
        try:
            for c in ([col] if col is not None else vector_collections()):
                while ids := c.get(where=where, limit=batch, include=[])["ids"]:
                    c.delete(ids=ids)
                    deleted += len(ids)
                    if set(ids) & set(c.get(ids=ids, include=[])["ids"]):
                        raise RuntimeError("User vectors remained after deletion")
            return deleted
        except Exception as exc:
            if not _transient(exc):
                raise
            if attempt == attempts:
                raise VectorStoreUnavailable("ChromaDB unavailable during user vector cleanup") from exc
            time.sleep(0.2 * attempt)
    return deleted
