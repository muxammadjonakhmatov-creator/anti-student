from pydantic import BaseModel, ConfigDict, Field


class ClarificationQuestionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_key: str = Field(min_length=1, max_length=80)
    question_text: str = Field(min_length=5, max_length=1000)


class AnalysisPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_type: str = Field(min_length=1, max_length=80)
    topic: str = Field(min_length=1, max_length=300)
    requirements: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    clarification_questions: list[ClarificationQuestionSpec] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)


class DraftSectionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    heading: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=5, max_length=15000)


class DraftPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    sections: list[DraftSectionSpec] = Field(min_length=1)
    unverified_sources_note: str | None = None


class ClarificationAnswerContext(BaseModel):
    field_key: str
    question_text: str
    answer_text: str


class AIContext(BaseModel):
    course_name: str
    title: str
    instructions: str | None = None
    document_texts: list[str] = Field(default_factory=list)
    clarification_answers: list[ClarificationAnswerContext] = Field(default_factory=list)


class AIProviderResult(BaseModel):
    payload: AnalysisPayload
    provider: str
    model_name: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float


class AIDraftResult(BaseModel):
    payload: DraftPayload
    provider: str
    model_name: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
