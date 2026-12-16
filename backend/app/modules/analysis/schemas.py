from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class AnalyzeRequest(BaseModel):
    ai_consent_accepted: bool = False
    request_id: str | None = None


class ClarificationAnswerRequest(BaseModel):
    answer_text: str
    request_id: str | None = None

    @field_validator("answer_text")
    @classmethod
    def validate_answer_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Javob matni bo‘sh bo‘lishi mumkin emas")
        return cleaned


class ClarificationItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assignment_id: UUID
    analysis_id: UUID
    field_key: str
    question_text: str
    status: Literal["open", "answered"]
    answer_text: str | None = None
    asked_at: datetime
    answered_at: datetime | None = None


class AssignmentAnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assignment_id: UUID
    provider: str
    model_name: str
    task_type: str
    topic: str
    requirements_json: list[str]
    missing_fields_json: list[str]
    confidence: float
    evidence_json: list[str]
    result_status: str
    created_at: datetime


class UsageSummaryOut(BaseModel):
    total_runs: int
    total_input_tokens: int
    total_output_tokens: int
    total_estimated_cost_usd: float


class AnalysisOverviewOut(BaseModel):
    assignment_id: UUID
    assignment_status: str
    latest_analysis: AssignmentAnalysisOut | None = None
    clarifications: list[ClarificationItemOut] = []
    usage_summary: UsageSummaryOut
