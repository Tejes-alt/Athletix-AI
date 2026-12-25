import uuid
from datetime import datetime,timezone
from app.vision import detector
from app.vision.image_quality import load_image,ImageError
from app.vision.landmark_extractor import extract
from app.vision.angle_calculator import joint_angles
from app.vision.annotation import annotate
from app.biomechanics.fitness.squat_analyser import SquatAnalyser
def inspect(data,mime):
    rgb,notes=load_image(data,mime)
    return rgb,dict(content_type=mime,size_bytes=len(data),width=rgb.shape[1],height=rgb.shape[0],warnings=notes)
def analyse_squat(data,mime,athlete_id):
    rgb,meta=inspect(data,mime)
    poses=detector.detect(rgb)
    if len(poses)!=1: raise ImageError("No person detected" if not poses else "Use a photo with only one person")
    lm=extract(poses[0]); angles=joint_angles(lm,meta["width"],meta["height"])
    used=[p["visibility"] for n,p in lm.items() if p["detected"] and n.split("_")[-1] in ("shoulder","hip","knee","ankle")]
    return dict(assessment_id=str(uuid.uuid4()),athlete_id=athlete_id,sport="fitness",technique="squat",created_at=datetime.now(timezone.utc),image=meta,
      landmarks=lm,angles=angles,confidence=sum(used)/8,**SquatAnalyser().analyse(lm,angles),
      limitations=["One photo cannot show movement quality across a repetition","Angles are 2D projections and change with camera position","Not a medical diagnosis"],
      annotated_image=annotate(rgb,lm,angles))
