import base64, cv2
from app.vision.angle_calculator import JOINTS
def annotate(rgb,lm,angles):
    img=cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR); h,w=img.shape[:2]; t=max(2,w//320)
    pt=lambda n:(int(lm[n]["x"]*w),int(lm[n]["y"]*h))
    pairs={p for v in JOINTS.values() for p in zip(v,v[1:])}|{("left_shoulder","right_shoulder"),("left_hip","right_hip")}
    pairs|={(f"{s}_{a}",f"{s}_{b}") for s in ("left","right") for a,b in (("ankle","heel"),("heel","foot_index"),("ankle","foot_index"))}
    for a,b in pairs:
        if lm[a]["detected"] and lm[b]["detected"]: cv2.line(img,pt(a),pt(b),(255,224,39),t,cv2.LINE_AA)
    for n,p in lm.items():
        if p["detected"]: cv2.circle(img,pt(n),t*2,(255,255,255),-1,cv2.LINE_AA)
    for k,v in angles.items():
        if v is not None:
            for col,th in (((0,0,0),t*2),((255,255,255),max(1,t//2))):
                cv2.putText(img,f"{v:.0f}",pt(JOINTS[k][1]),0,w/1400+.3,col,th,cv2.LINE_AA)
    return "data:image/jpeg;base64,"+base64.b64encode(cv2.imencode(".jpg",img)[1]).decode()
