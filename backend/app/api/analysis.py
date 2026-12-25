import asyncio, logging
from fastapi import APIRouter,Depends,HTTPException,UploadFile
from pymongo.errors import PyMongoError
from app.api.routes import me
from app.repositories import assessment_repository as repo
from app.schemas.analysis import Assessment,ImageMeta
from app.services import analysis_service as service
from app.services.compare_service import compare
from app.vision.detector import DetectorUnavailable
from app.vision.image_quality import ImageError,MAX_BYTES
log=logging.getLogger(__name__); router=APIRouter(prefix="/api/v1/analysis"); slots=asyncio.Semaphore(2)
async def run(fn,file,*args):
    data=await file.read(MAX_BYTES+1)
    try:
        async with slots: return await asyncio.to_thread(fn,data,file.content_type,*args)
    except ImageError as e: raise HTTPException(e.status,str(e))
    except DetectorUnavailable as e: raise HTTPException(503,str(e))
async def db(call):
    try: return await call
    except PyMongoError: raise HTTPException(503,"Database unavailable")
@router.post("/upload",response_model=ImageMeta)
async def upload(file:UploadFile,user=Depends(me)):
    return (await run(service.inspect,file))[1]
@router.post("/squat",response_model=Assessment,status_code=201)
async def squat(file:UploadFile,user=Depends(me)):
    result=await run(service.analyse_squat,file,user.id)
    try: await repo.save(result); result["saved"]=True
    except PyMongoError: log.warning("Assessment %s not saved",result["assessment_id"])
    return result
@router.get("/history",response_model=list[Assessment])
async def history(user=Depends(me)):
    return await db(repo.history(user.id))
@router.get("/compare")
async def comparison(a:str,b:str,user=Depends(me)):
    if a==b: raise HTTPException(422,"Choose two different assessments")
    x,y=await db(repo.get(a,user.id)),await db(repo.get(b,user.id))
    if not x or not y: raise HTTPException(404,"Assessment not found")
    return compare(x,y)
@router.get("/{assessment_id}",response_model=Assessment)
async def one(assessment_id:str,user=Depends(me)):
    found=await db(repo.get(assessment_id,user.id))
    if not found: raise HTTPException(404,"Assessment not found")
    return found
@router.delete("/{assessment_id}",status_code=204)
async def remove(assessment_id:str,user=Depends(me)):
    if not await db(repo.delete(assessment_id,user.id)): raise HTTPException(404,"Assessment not found")
