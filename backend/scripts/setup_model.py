"""Fetch the pose model once and verify it. Usage: python -m scripts.setup_model"""
import hashlib,os,sys,urllib.request
URL="https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task"
from app.vision.detector import SHA256,model_path,valid
p=model_path()
if not valid(p):
    os.makedirs(os.path.dirname(p) or ".",exist_ok=True)
    data=urllib.request.urlopen(URL,timeout=120).read()
    if hashlib.sha256(data).hexdigest()!=SHA256: sys.exit("Checksum mismatch; model not saved")
    open(p,"wb").write(data)
print("Model ready:",p)
