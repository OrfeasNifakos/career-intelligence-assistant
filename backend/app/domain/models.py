"""Core entities. Pydantic is used for validation only; nothing here touches I/O."""

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentKind(StrEnum):
    RESUME = "resume"
    JOB = "job"


# --- Structured profiles: the contract for LLM extraction output -----------------


class Experience(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    organisation: str
    start: str = Field(description="Start date as written in the resume, or empty if absent")
    end: str = Field(description="End date as written, 'Present' if ongoing, or empty if absent")
    highlights: list[str] = Field(description="Achievements and responsibilities, one per item")


class ResumeProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str = Field(description="One-line professional summary of the candidate")
    skills: list[str] = Field(description="Distinct skills, tools and technologies mentioned")
    experience: list[Experience]
    education: list[str]


class Requirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(description="One requirement, rephrased to stand on its own")
    category: Literal["skill", "experience", "education", "other"]
    priority: Literal["must_have", "nice_to_have"]


class JobProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    organisation: str = Field(description="Hiring organisation, or empty if not stated")
    summary: str = Field(description="Two-sentence summary of the role")
    requirements: list[Requirement]


Profile = ResumeProfile | JobProfile


# --- Stored entities --------------------------------------------------------------


class Chunk(BaseModel):
    """A retrievable passage. `section` is the heading it was found under."""

    index: int
    section: str
    text: str


class EmbeddedChunk(Chunk):
    embedding: list[float]


class Document(BaseModel):
    id: UUID
    kind: DocumentKind
    title: str
    filename: str | None
    text: str
    profile: Profile
    created_at: datetime


class DocumentSummary(BaseModel):
    id: UUID
    kind: DocumentKind
    title: str
    filename: str | None
    chunk_count: int
    created_at: datetime


class RetrievedChunk(BaseModel):
    """A chunk returned by search, with enough context to cite it."""

    chunk_id: UUID
    document_id: UUID
    document_title: str
    kind: DocumentKind
    section: str
    text: str
    score: float


# --- Fit analysis -------------------------------------------------------------------

FitStatus = Literal["met", "partial", "missing"]


class RequirementJudgement(BaseModel):
    """The LLM's verdict on one requirement. `evidence_refs` cite candidate passages."""

    model_config = ConfigDict(extra="forbid")

    requirement_index: int
    status: FitStatus
    rationale: str = Field(description="One sentence explaining the verdict")
    evidence_refs: list[str] = Field(description="Refs of the passages that support the verdict")


class FitJudgement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(description="Two or three sentences on overall fit and the main gaps")
    items: list[RequirementJudgement]


class Evidence(BaseModel):
    section: str
    text: str


class RequirementFit(BaseModel):
    requirement: Requirement
    status: FitStatus
    rationale: str
    evidence: list[Evidence]


class FitReport(BaseModel):
    job_id: UUID
    job_title: str
    resume_id: UUID
    resume_title: str
    score: int = Field(description="0 to 100, computed from the verdicts, not by the LLM")
    summary: str
    items: list[RequirementFit]
