import asyncio,os,uuid
from pathlib import Path
import pytest
from pymongo.errors import DuplicateKeyError,PyMongoError
from app.core.config import get_settings
from app.repositories import assessment_repository as repo
from app.services.analysis_service import analyse_squat
from app.vision import detector
PHOTO=os.getenv("TEST_PHOTO"); MONGO=os.getenv("MONGO_TEST_URI")
def real():
    return analyse_squat(Path(PHOTO).read_bytes(),"image/png" if PHOTO.endswith("png") else "image/jpeg","a1")
@pytest.mark.skipif(not PHOTO or not detector.valid(detector.model_path()),reason="needs TEST_PHOTO and model")
def test_real_inference():
    r=real(); found=[v for v in r["angles"].values() if v is not None]
    assert any(p["detected"] for p in r["landmarks"].values()) and found
    assert all(0<=v<=180 for v in found) and r["annotated_image"].startswith("data:image/jpeg")
@pytest.mark.skipif(not MONGO,reason="needs MONGO_TEST_URI")
def test_mongo(monkeypatch):
    monkeypatch.setattr(get_settings(),"mongo_uri",MONGO); monkeypatch.setattr(get_settings(),"mongo_db","t"+uuid.uuid4().hex)
    from datetime import datetime,timezone
    doc=dict(assessment_id="x",athlete_id="a1",created_at=datetime.now(timezone.utc),annotated_image="img")
    async def go():
        await repo.save(doc)
        assert (await repo.get("x","a1"))["annotated_image"]=="img"
        assert await repo.get("x","other") is None and await repo.get("none","a1") is None
        assert len(await repo.history("a1"))==1 and await repo.history("other")==[]
        with pytest.raises(DuplicateKeyError): await repo.save(doc)
        assert not await repo.delete("x","other")
        assert await repo.delete("x","a1") and await repo.get("x","a1") is None
        async with repo._client() as c:
            db=c[get_settings().mongo_db]
            assert await db.assessment_images.count_documents({})==0
            await db.assessment_images.insert_one({"assessment_id":"y"})
        with pytest.raises(DuplicateKeyError): await repo.save(doc|{"assessment_id":"y"})
        assert await repo.get("y","a1") is None
        monkeypatch.setattr(get_settings(),"mongo_uri","mongodb://127.0.0.1:1")
        with pytest.raises(PyMongoError): await repo.history("a1")
    asyncio.run(go())
