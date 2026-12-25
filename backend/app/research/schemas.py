"""Stage 6 Research Lab Pydantic schemas."""
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

ProjectStatus = Literal["draft", "planning", "active", "analysis", "completed", "archived"]
ProjectVisibility = Literal["private", "collaborators", "internal_readonly"]
HypothesisStatus = Literal["draft", "reviewed", "preregistered", "testing", "supported", "not_supported", "inconclusive", "archived"]
StudyDesign = Literal["observational", "cross_sectional", "longitudinal", "pre_post", "controlled_experiment", "repeated_measures", "case_study"]
ExperimentStatus = Literal["draft", "protocol_review", "preregistered", "recruiting", "collecting", "analysis", "completed", "archived", "paused", "cancelled", "terminated"]
CollabRole = Literal["owner", "researcher", "collaborator", "reviewer", "observer"]
FindingStatus = Literal["draft", "reviewed", "published_internal", "rejected"]
CorrectionMethod = Literal["none", "bonferroni", "holm", "fdr_bh"]


class ProjectCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    domain: str = Field(default="sports_performance", max_length=80)
    research_question: str = Field(min_length=5, max_length=1000)
    objectives: list[str] = Field(default_factory=list, max_length=15)
    visibility: ProjectVisibility = "private"
    tags: list[str] = Field(default_factory=list, max_length=12)


class ProjectUpdate(BaseModel):
    title: str | None = Field(None, min_length=2, max_length=160)
    description: str | None = Field(None, max_length=2000)
    research_question: str | None = Field(None, min_length=5, max_length=1000)
    objectives: list[str] | None = None
    status: ProjectStatus | None = None
    visibility: ProjectVisibility | None = None
    tags: list[str] | None = None


class HypothesisCreate(BaseModel):
    project_id: str = Field(min_length=1)
    title: str = Field(min_length=2, max_length=160)
    research_question: str = Field(min_length=5, max_length=1000)
    null_hypothesis: str = Field(min_length=5, max_length=1000)
    alternative_hypothesis: str = Field(min_length=5, max_length=1000)
    independent_variable: str = Field(min_length=1, max_length=120)
    dependent_variable: str = Field(min_length=1, max_length=120)
    control_variables: list[str] = Field(default_factory=list, max_length=15)
    expected_direction: Literal["positive", "negative", "two_sided", "unspecified"] = "two_sided"
    target_population: str = Field(default="", max_length=300)
    sport: str = Field(default="", max_length=80)
    measurement_method: str = Field(default="", max_length=400)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class HypothesisStatusUpdate(BaseModel):
    status: HypothesisStatus
    review_notes: str | None = Field(None, max_length=1000)
    linked_analysis_id: str | None = None


class VariableDef(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    role: Literal["independent", "dependent", "control", "confounding"] = "dependent"
    data_type: Literal["continuous", "categorical", "ordinal", "binary"] = "continuous"
    unit: str = Field(default="", max_length=30)
    definition: str = Field(default="", max_length=300)
    missing_policy: Literal["exclude_pairwise", "exclude_listwise", "report_only"] = "report_only"


class ExperimentCreate(BaseModel):
    project_id: str = Field(min_length=1)
    hypothesis_id: str | None = None
    name: str = Field(min_length=2, max_length=160)
    objective: str = Field(default="", max_length=1000)
    study_design: StudyDesign = "pre_post"
    duration_weeks: int = Field(default=4, ge=1, le=104)
    population: str = Field(default="", max_length=300)
    inclusion_criteria: list[str] = Field(default_factory=list, max_length=15)
    exclusion_criteria: list[str] = Field(default_factory=list, max_length=15)
    sample_size_target: int = Field(default=10, ge=1, le=10000)
    intervention: str = Field(default="", max_length=1000)
    control_condition: str = Field(default="", max_length=1000)
    variables: list[VariableDef] = Field(default_factory=list, max_length=30)
    protocol_text: str = Field(default="", max_length=5000)
    safety_notes: list[str] = Field(default_factory=list, max_length=10)


class ExperimentUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=160)
    status: ExperimentStatus | None = None
    protocol_text: str | None = Field(None, max_length=5000)
    deviation_reason: str | None = Field(None, max_length=500)


class CohortCreate(BaseModel):
    project_id: str = Field(min_length=1)
    name: str = Field(min_length=2, max_length=120)
    sport: str = Field(default="", max_length=80)
    training_level: str = Field(default="", max_length=60)
    description: str = Field(default="", max_length=500)


class ParticipantCreate(BaseModel):
    project_id: str = Field(min_length=1)
    cohort_id: str | None = None
    pseudonym_id: str = Field(min_length=2, max_length=60)
    athlete_id: str | None = None
    consent_research: bool = False
    consent_data_collection: bool = False
    consent_video_biomechanics: bool = False
    consent_ai_analysis: bool = False


class DatasetCreate(BaseModel):
    project_id: str = Field(min_length=1)
    experiment_id: str | None = None
    name: str = Field(min_length=2, max_length=140)
    source: str = Field(default="manual_entry", max_length=80)
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=5000)
    units: dict[str, str] = Field(default_factory=dict)


class AnalysisRequest(BaseModel):
    project_id: str = Field(min_length=1)
    experiment_id: str | None = None
    dataset_id: str = Field(min_length=1)
    method: Literal[
        "descriptive", "independent_ttest", "paired_ttest", "mann_whitney_u",
        "wilcoxon", "one_way_anova", "pearson", "spearman", "linear_regression", "chi_square"
    ]
    x_column: str | None = None
    y_column: str | None = None
    group_column: str | None = None
    alpha: float = Field(default=0.05, gt=0.0001, lt=0.5)
    correction: CorrectionMethod = "none"


class PowerAnalysisRequest(BaseModel):
    design: Literal["independent_ttest", "paired_ttest"] = "paired_ttest"
    effect_size_d: float = Field(gt=0.05, le=5.0)
    alpha: float = Field(default=0.05, gt=0.0001, lt=0.5)
    power: float = Field(default=0.80, gt=0.1, lt=0.999)


class FindingCreate(BaseModel):
    project_id: str = Field(min_length=1)
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=5, max_length=2000)
    hypothesis_id: str | None = None
    experiment_id: str | None = None
    dataset_id: str | None = None
    analysis_id: str | None = None
    evidence_refs: list[str] = Field(default_factory=list, max_length=20)
    confidence_note: str = Field(default="preliminary", max_length=400)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class CollaboratorAdd(BaseModel):
    user_id: str = Field(min_length=1)
    role: CollabRole = "researcher"


class ResearchAssistantRequest(BaseModel):
    project_id: str = Field(min_length=1)
    prompt: str = Field(min_length=3, max_length=2000)
    analysis_id: str | None = None


class ResearchAssistantOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    response: str = Field(min_length=5, max_length=2500)
    suggestions: list[str] = Field(default_factory=list, max_length=8)
    potential_confounders: list[str] = Field(default_factory=list, max_length=8)
    limitations: list[str] = Field(min_length=1, max_length=8)
    citations: list[str] = Field(default_factory=list, max_length=10)
    ai_generated_interpretation: Literal[True] = True
    medical_diagnosis: Literal[False] = False
