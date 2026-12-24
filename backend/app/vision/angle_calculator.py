import numpy as np
JOINTS={f"{s}_{j}":tuple(f"{s}_{p}" for p in t) for s in ("left","right") for j,t in
 dict(knee=("hip","knee","ankle"),hip=("shoulder","hip","knee"),elbow=("shoulder","elbow","wrist")).items()}
def calculate_angle(point_a,point_b,point_c):
    if None in (point_a,point_b,point_c): return None
    a=np.subtract(point_a,point_b); c=np.subtract(point_c,point_b)
    n=np.linalg.norm(a)*np.linalg.norm(c)
    return None if n<1e-9 else float(np.degrees(np.arccos(np.clip(a@c/n,-1,1))))
def joint_angles(lm,w,h):
    pt=lambda n:(lm[n]["x"]*w,lm[n]["y"]*h) if lm.get(n,{}).get("detected") else None
    return {k:calculate_angle(*map(pt,v)) for k,v in JOINTS.items()}
