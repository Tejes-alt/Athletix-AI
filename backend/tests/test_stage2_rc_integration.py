"""Real MongoDB + a real, isolated ChromaDB server + the real ingestion and deletion workers.

Set MONGO_TEST_URI to run. Only the embedding model is replaced by a deterministic function.
"""
import asyncio, hashlib, os, shutil, socket, subprocess, sys, time, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
import httpx, pytest
from pymongo.asynchronous.collection import AsyncCollection
from app.core.config import get_settings
from app.main import app
from app.rag import ingestion, kb, ownership
from app.rag.worker import IngestionWorker
from app.repositories import assessment_repository, auth_repository
from app.services import deletion_worker, email_service

URI = os.getenv("MONGO_TEST_URI")
pytestmark = pytest.mark.skipif(not URI, reason="MONGO_TEST_URI not set")
PW = "Athletix!2026#Safe"


class Chroma:
    def __init__(self, path):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.path, self.proc = path, None
        self.url = f"http://127.0.0.1:{self.port}"

    def start(self):
        exe = shutil.which("chroma") or str(Path(sys.executable).parent / "chroma")
        self.proc = subprocess.Popen([exe, "run", "--path", str(self.path), "--host", "127.0.0.1", "--port", str(self.port)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(150):
            try:
                if httpx.get(f"{self.url}/api/v2/heartbeat", timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.2)
        raise RuntimeError("ChromaDB did not start")

    def stop(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait(timeout=10)
            self.proc = None


async def fake_embed(texts, kind):
    return [[1.0] + [b / 2550 for b in hashlib.sha256(t.encode()).digest()[:7]] for t in texts]


@pytest.fixture
def env(tmp_path, monkeypatch):
    chroma = Chroma(tmp_path / "chroma")
    chroma.start()
    name = f"athletix_it_{uuid.uuid4().hex[:10]}"
    for key, value in dict(MONGO_URI=URI, MONGO_DB=name, CHROMA_URL=chroma.url, APP_ENV="development", EMAIL_PROVIDER="console",
                           CHUNK_SIZE="200", CHUNK_OVERLAP="0", EMBEDDING_CACHE_PATH=str(tmp_path / "cache.sqlite3"),
                           EXPORT_STORAGE_DIR=str(tmp_path / "exports")).items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    monkeypatch.setattr(kb, "embed", fake_embed)
    monkeypatch.setattr(auth_repository, "_client", None)
    monkeypatch.setattr(ingestion, "_client", None)
    email_service.clear_outbox()
    yield chroma
    chroma.stop()
    from pymongo import MongoClient
    MongoClient(URI).drop_database(name)
    get_settings.cache_clear()


def run(scenario):
    async def main():
        await auth_repository.ensure_auth_indexes()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            await scenario(client)
    asyncio.run(main())


async def account(client, email):
    r = await client.post("/api/v1/auth/register", json=dict(full_name="Test Person", email=email, password=PW,
                          password_confirm=PW, role="athlete", accepted_terms=True))
    assert r.status_code == 201, r.text
    token = email_service.DEV_OUTBOX[-1]["meta"]["token"]
    assert (await client.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 200
    body = (await client.post("/api/v1/auth/login", json={"email": email, "password": PW})).json()
    return body["user"]["id"], {"Authorization": f"Bearer {body['access_token']}"}


async def index(title, text, **scope):
    """The real pipeline: validated upload -> durable job -> ingestion worker -> ChromaDB."""
    job = await ingestion.enqueue(f"{title}.txt", text.encode(), dict(title=title, author="A", url="test://x", topic="t",
                                  verified=False, review_status="pending", **scope))
    assert await IngestionWorker("it").run_once()
    assert (await ingestion.get_job(job["doc"]))["status"] == "completed"
    assert kb.review(kb.collection(), job["doc"], True, "reviewer")
    return job["doc"]


def body(tag):
    return " ".join(f"{tag} sentence {i} about squat depth and knee tracking." for i in range(20))


async def assessment(athlete):
    key = str(uuid.uuid4())
    await assessment_repository.save(dict(assessment_id=key, athlete_id=athlete, created_at=datetime.now(timezone.utc),
                                          annotated_image="data:image/jpeg;base64,AAAA"))
    return key


def chunks(**where):
    return kb.collection().get(where=where or None, include=["metadatas"])["metadatas"]


async def request_deletion(client, uid, headers):
    r = await client.request("DELETE", "/api/v1/account", headers=headers, json={"confirmation": "DELETE", "password": PW})
    assert r.status_code == 200, r.text
    await make_due(uid)


async def make_due(uid):
    await auth_repository.db().users.update_one({"_id": uid}, {"$set": {"delete_after": datetime.now(timezone.utc) - timedelta(seconds=1)}})


async def work(uid):
    assert await deletion_worker.AccountDeletionWorker("it-del").run_once()
    return await auth_repository.db().users.find_one({"_id": uid})


async def seen(viewer):
    return {s["title"] for s in await kb.retrieve("squat", viewer=viewer)}


def test_account_deletion_end_to_end(env, monkeypatch):
    monkeypatch.setenv("RETRIEVAL_COUNT", "100")
    monkeypatch.setenv("RETRIEVAL_MAX_DISTANCE", "2")
    get_settings.cache_clear()

    async def scenario(client):
        d = auth_repository.db()
        a, ha = await account(client, "a@example.com")
        b, _ = await account(client, "b@example.com")
        for n in (1, 2):
            await index(f"a{n}", body(f"alpha{n}"), owner_id=a)
            await index(f"b{n}", body(f"bravo{n}"), owner_id=b)
        await index("shared", body("common"), is_shared=True)
        # identical bytes from two users are two separate documents
        twin_a, twin_b = await index("twin-a", body("same"), owner_id=a), await index("twin-b", body("same"), owner_id=b)
        assert twin_a != twin_b

        metas = chunks()
        assert len(metas) > 14
        for m in metas:
            assert m["document_id"] == m["doc"] and m["source_type"]
            assert (m["is_shared"] is True and "owner_id" not in m) or (m["is_shared"] is False and m["owner_id"] in (a, b))
        assert len(chunks(owner_id=a)) > 3
        assert await seen(a) == {"a1", "a2", "twin-a", "shared"}
        assert await seen(b) == {"b1", "b2", "twin-b", "shared"}
        assert await seen(None) == await seen("some-coach") == {"shared"}

        first, second, theirs = await assessment(a), await assessment(a), await assessment(b)
        await d.assessment_images.drop_indexes()  # allow several images for one assessment
        await d.assessment_images.insert_one({"assessment_id": first, "athlete_id": a, "data": "x"})
        await d.assessment_images.insert_one({"assessment_id": second, "data": "legacy, no athlete_id"})
        await d.assessment_images.insert_one({"assessment_id": "gone", "athlete_id": a, "data": "orphan"})
        await d.assessment_images.insert_one({"assessment_id": "gone-unknown", "data": "unattributable orphan"})
        await d.shared_assets.insert_one({"name": "demo"})

        await request_deletion(client, a, ha)
        user = await work(a)
        assert user["status"] == "deleted", user.get("deletion_last_error")
        left = [(i["assessment_id"], i.get("athlete_id")) for i in await d.assessment_images.find({}).to_list(None)]
        assert sorted(left, key=str) == sorted([(theirs, b), ("gone-unknown", None)], key=str)
        assert await d.assessments.count_documents({"athlete_id": a}) == 0
        assert await d.assessments.count_documents({"athlete_id": b}) == 1
        assert await d.shared_assets.count_documents({}) == 1
        assert chunks(owner_id=a) == [] and chunks(owner_id=b) and chunks(is_shared=True)
        assert await ingestion.records().count_documents({"meta.owner_id": a}) == 0
        assert await ingestion.records().count_documents({"meta.owner_id": b}) == 3
        assert await seen(a) == {"shared"}
        assert await seen(b) == {"b1", "b2", "twin-b", "shared"}
        # repeating is safe: nothing left to claim, and the cleanup itself is a no-op
        assert not await deletion_worker.AccountDeletionWorker("again").run_once()
        assert kb.delete_user_vectors(a) == 0

    run(scenario)


def test_chroma_outage_never_completes_deletion_and_retry_finishes(env, monkeypatch):
    async def scenario(client):
        a, ha = await account(client, "a@example.com")
        await index("a1", body("alpha"), owner_id=a)
        await index("shared", body("common"), is_shared=True)
        await assessment(a)
        await request_deletion(client, a, ha)
        env.stop()
        for _ in range(deletion_worker.MAX_DELETION_RETRIES + 2):  # an outage is never terminal
            user = await work(a)
            assert user["status"] == "pending_deletion" and user["deletion_last_error"] == "VectorStoreUnavailable"
            assert user["deletion_progress"] == {"export_artifacts": "done", "assessment_images": "done"}
            assert user["email"] == "a@example.com"
            await make_due(a)
        env.start()
        assert chunks(owner_id=a)

        async def must_not_repeat(*args, **kwargs):
            raise AssertionError("completed resource was repeated")
        monkeypatch.setattr(deletion_worker, "_delete_assessment_images", must_not_repeat)
        assert (await work(a))["status"] == "deleted"
        assert chunks(owner_id=a) == [] and chunks(is_shared=True)

    run(scenario)


def test_image_storage_failure_keeps_evidence_and_is_retryable(env, monkeypatch):
    async def scenario(client):
        d = auth_repository.db()
        a, ha = await account(client, "a@example.com")
        await assessment(a)
        await request_deletion(client, a, ha)
        real = AsyncCollection.delete_many

        async def broken(self, *args, **kwargs):
            if self.name == "assessment_images":
                raise ConnectionError("storage down")
            return await real(self, *args, **kwargs)
        monkeypatch.setattr(AsyncCollection, "delete_many", broken)
        assert (await work(a))["status"] == "pending_deletion"
        assert await d.assessment_images.count_documents({}) == 1
        assert await d.assessments.count_documents({"athlete_id": a}) == 1
        # an account with a partially executed deletion must not be reactivated
        r = await client.post("/api/v1/account/cancel-deletion-with-password", json={"email": "a@example.com", "password": PW})
        assert r.status_code == 409
        monkeypatch.setattr(AsyncCollection, "delete_many", real)
        await make_due(a)
        assert (await work(a))["status"] == "deleted"
        assert await d.assessment_images.count_documents({}) == 0

    run(scenario)


def test_permanent_failure_stays_visible_until_requeued(env):
    async def scenario(client):
        d = auth_repository.db()
        a, ha = await account(client, "a@example.com")
        b, _ = await account(client, "b@example.com")
        key = await assessment(a)
        await d.assessment_images.update_one({"assessment_id": key}, {"$set": {"athlete_id": b}})  # contradiction
        await request_deletion(client, a, ha)
        for _ in range(deletion_worker.MAX_DELETION_RETRIES):
            user = await work(a)
            await make_due(a) if user["status"] == "pending_deletion" else None
        assert user["status"] == "deletion_failed" and user["deletion_last_error"] == "OwnershipConflict"
        assert await d.assessment_images.count_documents({}) == 1  # never guessed, never removed
        await d.assessment_images.update_one({"assessment_id": key}, {"$set": {"athlete_id": a}})
        assert await deletion_worker.requeue_failed_deletion(a)
        assert (await work(a))["status"] == "deleted"

    run(scenario)


def test_historical_vectors_are_reconciled_without_guessing(env):
    async def scenario(client):
        col = kb.collection()
        await ingestion.records().insert_one({"_id": "mine", "meta": {"owner_id": "u1"}, "status": "completed"})
        for doc, extra in (("adminkb", {"uploaded_by": "admin"}), ("mine", {}), ("mystery", {})):
            col.add(ids=[f"{doc}:0"], embeddings=await fake_embed([doc], "document"), documents=[doc],
                    metadatas=[{"doc": doc, "verified": True, "title": doc, "author": "A", "url": "u", "page": 0, **extra}])
        expected = {"shared": 1, "personal": 1, "unresolved": 1}
        assert await ownership.reconcile(dry_run=True) == expected
        assert "is_shared" not in chunks(doc="adminkb")[0]
        assert await ownership.reconcile() == expected
        assert await ownership.reconcile() == {"shared": 0, "personal": 0, "unresolved": 1}  # idempotent
        assert chunks(doc="adminkb")[0]["is_shared"] is True
        assert chunks(doc="mine")[0]["owner_id"] == "u1"
        assert "is_shared" not in chunks(doc="mystery")[0]
        assert await ownership._unresolved().count_documents({"doc": "mystery"}) == 1
        r = await kb.retrieve("x", viewer="u2")
        assert "mystery" not in {s["title"] for s in r}
        kb.delete_user_vectors("u1")
        assert chunks(doc="mine") == [] and chunks(doc="mystery") and chunks(doc="adminkb")
        assert await ownership.assign("mystery", shared=True) == 1
        assert await ownership._unresolved().count_documents({}) == 0

    run(scenario)


def test_ownership_is_mandatory_and_cancel_works_signed_out(env):
    async def scenario(client):
        meta = dict(title="T", author="A", url="test://x", topic="t")
        for scope in ({}, {"source_type": "personal_document", "is_shared": True}, {"owner_id": "u", "is_shared": True}):
            with pytest.raises(ValueError):
                await ingestion.enqueue("x.txt", b"Some text.", {**meta, **scope})
        assert await ingestion.records().count_documents({}) == 0

        a, ha = await account(client, "a@example.com")
        await request_deletion(client, a, ha)
        assert (await client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": PW})).status_code == 403
        url = "/api/v1/account/cancel-deletion-with-password"
        assert (await client.post(url, json={"email": "a@example.com", "password": "Wrong!Pass123"})).status_code == 401
        assert (await client.post(url, json={"email": "a@example.com", "password": PW})).status_code == 200
        assert (await client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": PW})).status_code == 200

    run(scenario)
