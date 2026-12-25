from app.biomechanics.base_analyser import BaseAnalyser
import os
# EXPERIMENTAL thresholds in degrees: not scientifically validated.
RULES={k:float(os.getenv(f"SQUAT_{k.upper()}",v)) for k,v in dict(bent_knee=140,deep_knee=100,asymmetry=15).items()}
class SquatAnalyser(BaseAnalyser):
    def analyse(s,landmarks,angles):
        sides=[x for x in ("left","right") if angles.get(f"{x}_knee") is not None and angles.get(f"{x}_hip") is not None]
        good,concerns=[],[]
        if len(sides)==1: concerns.append(f"Only the {sides[0]} side was measurable, so left and right were not compared")
        if not sides:
            return dict(status="insufficient_data",positives=good,concerns=concerns,
              next_steps=["Retake with shoulders, hips, knees and ankles in frame, from the side, in even light"])
        knees=[angles[f"{x}_knee"] for x in sides]; low=min(knees)
        if low>RULES["bent_knee"]: status="not_in_squat"; concerns.append("The knees are close to straight, so squat depth cannot be judged")
        else:
            status="assessed"
            if low<=RULES["deep_knee"]: good.append("Noticeable knee bend in this frame")
            else: concerns.append("Knee bend is partial in this frame; this may be mid-movement")
        if len(knees)==2 and abs(knees[0]-knees[1])>RULES["asymmetry"]:
            concerns.append("Left and right knee angles differ; camera angle can cause this")
        return dict(status=status,positives=good,concerns=concerns,
          next_steps=["Photograph the lowest point from a true side view","Have a qualified coach review a full repetition"])
