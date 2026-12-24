from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field

Sport = Literal["cricket", "badminton", "basketball", "tennis", "fitness", "yoga"]
Items = Annotated[list[Annotated[str, Field(max_length=500)]], Field(max_length=8)]

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    sport: Sport = "fitness"
    conversation_id: str | None = None
    assessment_id: str | None = None

class CoachingFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=1500)
    positives: Items = []
    improvements: Items = []
    exercises: Items = []
    coaching_cues: Items = []
    safety_notes: Items = []
