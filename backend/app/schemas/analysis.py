from datetime import datetime
from pydantic import BaseModel
class Landmark(BaseModel):
    x:float; y:float; visibility:float; presence:float|None=None; detected:bool
class ImageMeta(BaseModel):
    content_type:str; size_bytes:int; width:int; height:int; warnings:list[str]=[]
class Assessment(BaseModel):
    assessment_id:str; athlete_id:str; sport:str="fitness"; technique:str="squat"; created_at:datetime
    image:ImageMeta; landmarks:dict[str,Landmark]; angles:dict[str,float|None]
    status:str; confidence:float; positives:list[str]; concerns:list[str]; next_steps:list[str]
    limitations:list[str]; saved:bool=False; annotated_image:str|None=None
