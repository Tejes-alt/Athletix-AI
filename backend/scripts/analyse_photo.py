"""Usage: python -m scripts.analyse_photo PHOTO [OUT.jpg]  (real inference, no database)"""
import base64,mimetypes,sys
from app.services.analysis_service import analyse_squat
r=analyse_squat(open(sys.argv[1],"rb").read(),mimetypes.guess_type(sys.argv[1])[0],"local")
print("status",r["status"],"confidence",round(r["confidence"],2))
print("detected",[n for n,p in r["landmarks"].items() if p["detected"]])
print("angles",{k:v and round(v,1) for k,v in r["angles"].items()})
open(sys.argv[2] if len(sys.argv)>2 else "annotated.jpg","wb").write(base64.b64decode(r["annotated_image"].split(",")[1]))
