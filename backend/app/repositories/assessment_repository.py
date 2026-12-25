import os
from datetime import timedelta
from pymongo import AsyncMongoClient
from app.core.config import get_settings
def _client():
    return AsyncMongoClient(get_settings().mongo_uri,serverSelectionTimeoutMS=1500,tz_aware=True)
async def save(doc):
    doc=dict(doc); image=doc.pop("annotated_image"); key=doc["assessment_id"]
    expires=doc["created_at"]+timedelta(days=int(os.getenv("RETENTION_DAYS","90")))
    async with _client() as c:
        db=c[get_settings().mongo_db]
        for col in (db.assessments,db.assessment_images):
            await col.create_index("assessment_id",unique=True,sparse=True)
            await col.create_index("expires_at",expireAfterSeconds=0)
        # Record first: a duplicate stops here, and an image never exists without its record.
        await db.assessments.insert_one(doc|{"saved":True,"expires_at":expires})
        try: await db.assessment_images.insert_one(dict(assessment_id=key,athlete_id=doc.get("athlete_id"),data=image,expires_at=expires))
        except Exception:
            await db.assessments.delete_one({"assessment_id":key})
            raise
async def delete(key,athlete):
    async with _client() as c:
        db=c[get_settings().mongo_db]; q=dict(assessment_id=key,athlete_id=athlete)
        if not await db.assessments.find_one(q): return False
        await db.assessment_images.delete_one({"assessment_id":key})
        await db.assessments.delete_one(q)
        return True
async def get(key,athlete):
    async with _client() as c:
        db=c[get_settings().mongo_db]
        d=await db.assessments.find_one(dict(assessment_id=key,athlete_id=athlete),{"_id":0})
        if d:
            i=await db.assessment_images.find_one({"assessment_id":key})
            d["annotated_image"]=i and i["data"]
        return d
async def history(athlete):
    async with _client() as c:
        q=c[get_settings().mongo_db].assessments.find({"athlete_id":athlete},{"_id":0}).sort("created_at",-1).limit(50)
        return await q.to_list()
