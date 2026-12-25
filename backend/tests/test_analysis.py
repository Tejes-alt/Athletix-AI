import io, pytest
from types import SimpleNamespace as N
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.vision import detector
from app.vision.angle_calculator import calculate_angle
from app.repositories import assessment_repository as repo
c=TestClient(app)
def png(size=(400,600)):
    b=io.BytesIO(); Image.new("RGB",size,"gray").save(b,"PNG"); return b.getvalue()
def post(data,mime="image/png"): return c.post("/api/v1/analysis/squat",files={"file":("a.png",data,mime)})
def pose(vis=.9):
    p=[N(x=.5,y=.5,visibility=vis,presence=vis) for _ in range(33)]
    for i,x,y in ((11,.5,.3),(23,.4,.55),(25,.6,.57),(27,.55,.8)):
        for j in (i,i+1): p[j]=N(x=x,y=y,visibility=vis,presence=vis)
    return p
def test_angles():
    assert calculate_angle((1,0),(0,0),(0,1))==pytest.approx(90)
    assert calculate_angle((0,0),(0,0),(0,1)) is None
    assert calculate_angle(None,(0,0),(0,1)) is None
@pytest.mark.parametrize("data,mime,code",[(b"","image/png",422),(b"bad","image/png",422),(png(),"image/jpeg",415),(png(),"text/plain",415),(png((50,50)),"image/png",422),(b"0"*(8*1024*1024+1),"image/png",413)])
def test_rejects(data,mime,code): assert post(data,mime).status_code==code
def test_pipeline_and_persistence_call(monkeypatch):
    saved=[]
    async def save(d): saved.append(d)
    monkeypatch.setattr(repo,"save",save); monkeypatch.setattr(detector,"detect",lambda _:[pose()])
    r=post(png()); body=r.json()
    assert r.status_code==201 and body["status"]=="assessed" and body["saved"] and saved
    assert body["annotated_image"].startswith("data:image/jpeg")
def test_low_visibility_and_db_down(monkeypatch):
    from pymongo.errors import ConnectionFailure
    async def down(*a): raise ConnectionFailure()
    monkeypatch.setattr(repo,"save",down); monkeypatch.setattr(repo,"history",down)
    monkeypatch.setattr(detector,"detect",lambda _:[pose(.1)])
    body=post(png()).json()
    assert body["status"]=="insufficient_data" and not body["saved"] and body["angles"]["left_knee"] is None
    assert c.get("/api/v1/analysis/history").status_code==503
