from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Sport = Literal["cricket", "badminton", "basketball", "tennis", "fitness", "yoga"]
Items = Annotated[list[Annotated[str, Field(max_length=500)]], Field(max_length=8)]

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    sport: Sport = "fitness"
    conversation_id: str | None = None
    assessment_id: str | None = None
    compare_ids: list[str] | None = Field(None, min_length=2, max_length=2)

    @model_validator(mode="after")
    def one_context(self):
        if self.compare_ids:
            if self.assessment_id: raise ValueError("Attach one assessment or a comparison, not both")
            if len(set(self.compare_ids)) != 2: raise ValueError("Choose two different assessments")
        return self

class CoachingFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=1500)
    positives: Items = []
    improvements: Items = []
    exercises: Items = []
    coaching_cues: Items = []
    safety_notes: Items = []
    citations: Items = []

class Claim(BaseModel):
    claim: str
    citation_ids: list[str]

class SourceCard(BaseModel):
    id: str
    title: str = ""
    author: str = ""
    published: str = ""
    doi: str = ""
    url: str = ""
    page: int = 0
    excerpt: str = ""

class EvidenceFeedback(CoachingFeedback):
    """Server-built reply. The model never writes the evidence fields."""
    answer: str
    evidence_status: Literal["supported", "partially_supported", "general_guidance_only", "insufficient_evidence"]
    scientific_evidence: list[Claim] = []
    general_guidance: list[str] = []
    limitations: list[str] = []
    sources: list[SourceCard] = []
