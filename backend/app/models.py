"""Pydantic request models with validation rules."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Environment = Literal["production", "staging", "development", "testing", "other"]
Severity = Literal["critical", "high", "medium", "low"]
Outcome = Literal["success", "failed", "partial"]


class IncidentInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=4000)
    error_logs: str = Field(default="", max_length=20000)
    service: str = Field(min_length=1, max_length=100)
    language: str = Field(default="", max_length=50)
    framework: str = Field(default="", max_length=50)
    dependency: str = Field(default="", max_length=100)
    version: str = Field(default="", max_length=50)
    environment: Environment = "production"
    severity: Severity = "high"
    reporter: str = Field(default="", max_length=100)

    @model_validator(mode="after")
    def require_evidence(self) -> "IncidentInput":
        if len(self.description) < 10 and len(self.error_logs) < 10:
            raise ValueError("Provide a description or error logs (at least 10 characters).")
        return self


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    incident: IncidentInput
    use_memory: bool = True


class FeedbackInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    outcome: Outcome
    verified: bool = False
    applied_fix: str = Field(default="", max_length=4000)
    notes: str = Field(default="", max_length=2000)
    developer: str = Field(default="", max_length=100)

    @model_validator(mode="after")
    def require_human_verification(self) -> "FeedbackInput":
        if not self.verified:
            raise ValueError("Human verification is required: set verified=true only after you checked the outcome yourself.")
        if self.outcome == "failed" and len(self.notes) < 5:
            raise ValueError("Add a short note that explains why the fix failed.")
        return self


class PatternRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    focus: str = Field(default="", max_length=500)


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    limit: int = Field(default=12, ge=1, le=50)


class SeedRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    limit: int = Field(default=24, ge=1, le=100)


class RecallRequest(BaseModel):
    """Search stored incident history in Hindsight for one incident description."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    query: str = Field(min_length=2, max_length=2000, description="Incident text, error signature or question to search for.")
    service: str = Field(default="", max_length=100, description="Optional service name for compatibility ranking.")
    version: str = Field(default="", max_length=50, description="Optional version, used for major-version compatibility.")
    environment: Environment | None = Field(default=None, description="Optional environment for compatibility ranking.")
    limit: int = Field(default=8, ge=1, le=20, description="Maximum number of ranked evidence records to return.")
    budget: Literal["low", "mid", "high"] | None = Field(
        default=None, description="Optional Hindsight recall budget. Defaults to the server setting."
    )
