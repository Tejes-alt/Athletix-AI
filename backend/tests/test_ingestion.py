"""Real embedded Chroma; MongoDB and Ollama are mocked (in-memory async store)."""
import asyncio, chromadb, httpx, pytest, uuid
from datetime import datetime, timedelta, timezone
from pymongo.errors import DuplicateKeyError
from app.core.config import get_settings
from app.rag import ingestion, kb


class _Result:
    def __init__(self, matched: int):
        self.matched_count = matched
        self.deleted_count = matched


class _Cursor:
    def __init__(self, rows):
        self._rows = list(rows)

    def sort(self, key, direction=1):
        if isinstance(key, list):
            for field, d in reversed(key):
                self._rows.sort(key=lambda r: str(r.get(field) or ""), reverse=(d < 0))
        else:
            self._rows.sort(key=lambda r: r.get(key) or datetime.min.replace(tzinfo=timezone.utc), reverse=(direction < 0))
        return self

    def skip(self, n):
        self._rows = self._rows[n:]
        return self

    def limit(self, n):
        self._rows = self._rows[:n]
        return self

    async def to_list(self, limit=None):
        return self._rows[:limit] if limit is not None else list(self._rows)


class FakeStore:
    def __init__(self):
        self.d: dict[str, dict] = {}

    def _get_field(self, r: dict, path: str):
        cur = r
        for part in path.split("."):
            if not isinstance(cur, dict):
                return None
            cur = cur.get(part)
        return cur

    def _matches(self, r: dict, q: dict) -> bool:
        import re as _re
        for k, v in q.items():
            if k == "$or":
                if not any(self._matches(r, branch) for branch in v):
                    return False
            elif isinstance(v, dict):
                val = self._get_field(r, k)
                if "$ne" in v and val == v["$ne"]:
                    return False
                if "$in" in v and val not in v["$in"]:
                    return False
                if "$lt" in v and (val is None or not (val < v["$lt"])):
                    return False
                if "$lte" in v and (val is None or not (val <= v["$lte"])):
                    return False
                if "$gte" in v and (val is None or not (val >= v["$gte"])):
                    return False
                if "$regex" in v:
                    flags = _re.IGNORECASE if "i" in v.get("$options", "") else 0
                    if val is None or not _re.search(v["$regex"], str(val), flags):
                        return False
            else:
                if self._get_field(r, k) != v:
                    return False
        return True

    async def create_index(self, *_, **__):
        return None

    async def insert_one(self, r):
        if r["_id"] in self.d:
            raise DuplicateKeyError("dup")
        self.d[r["_id"]] = dict(r)

    async def find_one(self, q, proj=None):
        for r in self.d.values():
            if self._matches(r, q):
                out = dict(r)
                if proj and proj.get("raw") == 0:
                    out.pop("raw", None)
                return out
        return None

    def find(self, q, proj=None):
        rows = []
        for r in self.d.values():
            if self._matches(r, q):
                out = dict(r)
                if proj and proj.get("raw") == 0:
                    out.pop("raw", None)
                rows.append(out)
        return _Cursor(rows)

    async def count_documents(self, q):
        return sum(1 for r in self.d.values() if self._matches(r, q))

    async def update_one(self, q, u):
        for r in self.d.values():
            if self._matches(r, q):
                if "$set" in u:
                    r.update(u["$set"])
                if "$inc" in u:
                    for k, v in u["$inc"].items():
                        r[k] = r.get(k, 0) + v
                return _Result(1)
        return _Result(0)

    async def update_many(self, q, u):
        n = 0
        for r in self.d.values():
            if self._matches(r, q):
                if "$set" in u:
                    r.update(u["$set"])
                n += 1
        return _Result(n)

    async def delete_one(self, q):
        for k, r in list(self.d.items()):
            if self._matches(r, q):
                del self.d[k]
                return _Result(1)
        return _Result(0)

    async def find_one_and_update(self, q, u, sort=None, **_):
        candidates = [r for r in self.d.values() if self._matches(r, q)]
        if not candidates:
            return None
        if sort:
            field, direction = sort[0]
            candidates.sort(key=lambda r: r.get(field) or datetime.min.replace(tzinfo=timezone.utc), reverse=(direction < 0))
        r = candidates[0]
        if "$set" in u:
            r.update(u["$set"])
        if "$inc" in u:
            for k, v in u["$inc"].items():
                r[k] = r.get(k, 0) + v
        return dict(r)


def test_enqueue_claim_retry_duplicate_and_limit(tmp_path, monkeypatch):
    store, down = FakeStore(), [True]

    async def embed(texts, kind):
        if down[0]:
            raise httpx.ConnectError("secret-host")
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(ingestion, "records", lambda: store)
    monkeypatch.setattr(kb, "embed", embed)
    monkeypatch.setattr(get_settings(), "embedding_cache_path", str(tmp_path / "c.db"))
    monkeypatch.setattr(get_settings(), "ingestion_retry_base_seconds", 0.0)
    col = chromadb.EphemeralClient().create_collection(uuid.uuid4().hex, embedding_function=None)
    meta = dict(title="T", author="A", url="https://example.org/doc", topic="t", verified=False, review_status="pending", is_shared=True)

    async def go():
        enq = await ingestion.enqueue("a.txt", b"Knees track toes.", meta)
        assert enq["status"] == "queued" and enq["job_id"] and not enq["duplicate"]
        doc = enq["doc"]

        # Duplicate upload while queued returns duplicate without duplicating job
        dup = await ingestion.enqueue("a.txt", b"Knees track toes.", meta)
        assert dup["status"] == "duplicate" and dup["duplicate"]

        # Atomic claim: only one of two concurrent workers wins
        c1, c2 = await asyncio.gather(ingestion.claim_next("w1"), ingestion.claim_next("w2"))
        winners = [c for c in (c1, c2) if c is not None]
        assert len(winners) == 1
        rec = winners[0]

        # First attempt fails transiently (Ollama down) -> schedules retry with backoff
        res = await ingestion.process_job(rec, rec["worker_id"], rec["lease_token"], col=col)
        assert res["status"] == "queued" and res["retry_scheduled"] is True
        assert "secret" not in store.d[doc]["error_message"]

        # Force exhausted retries to test manual retry limit
        store.d[doc].update(status="failed", retries=get_settings().ingestion_max_retries)
        assert await ingestion.retry(doc, col) is None

        # Bring Ollama back and reset retries to 0 to test manual retry + completion
        down[0] = False
        store.d[doc].update(status="failed", retries=0)
        a, b = await asyncio.gather(ingestion.retry(doc, col), ingestion.retry(doc, col))
        assert len([x for x in (a, b) if x is not None]) == 1

        rec2 = await ingestion.claim_next("w-final")
        assert rec2 is not None
        out = await ingestion.process_job(rec2, "w-final", rec2["lease_token"], col=col)
        assert out["status"] == "completed" and len(col.get()["ids"]) == 1
        assert store.d[doc]["progress"] == 100

    asyncio.run(go())
