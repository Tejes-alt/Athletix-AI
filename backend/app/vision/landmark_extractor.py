IDS=dict(nose=0,left_shoulder=11,right_shoulder=12,left_elbow=13,right_elbow=14,left_wrist=15,right_wrist=16,
 left_hip=23,right_hip=24,left_knee=25,right_knee=26,left_ankle=27,right_ankle=28,left_heel=29,right_heel=30,
 left_foot_index=31,right_foot_index=32)
def extract(pose):
    out={}
    for n,i in IDS.items():
        p=pose[i]; v=p.visibility or 0.0; pr=p.presence
        ok=v>=0.5 and (pr is None or pr>=0.5) and 0<=p.x<=1 and 0<=p.y<=1
        out[n]=dict(x=p.x,y=p.y,visibility=v,presence=pr,detected=ok)
    return out
