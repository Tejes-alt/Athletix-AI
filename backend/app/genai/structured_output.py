import re
from pydantic import BaseModel, ConfigDict, Field

class TechniqueExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(max_length=800)
    measured_observations: list[str]
    positives: list[str]
    improvements: list[str]
    angle_explanations: list[str]
    exercises: list[str] = Field(max_length=5)
    coaching_cues: list[str]
    limitations: list[str] = Field(min_length=1)
    safety_notes: list[str] = Field(min_length=1)

def parse(text, angles):
    """Validate the schema and reject any degree value that was not measured (within 1 degree)."""
    out = TechniqueExplanation.model_validate_json((text or "").strip().removeprefix("```json").removesuffix("```"))
    measured = [v for v in angles.values() if v is not None]
    for n in re.findall(r"(\d+(?:\.\d+)?)\s*(?:°|degree)", out.model_dump_json()):
        if not any(abs(float(n) - v) <= 1 for v in measured):
            raise ValueError("unmeasured angle in response")
    return out
