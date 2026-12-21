"""Typed schemas. Everything crossing a trust boundary (LLM output, API input) is validated here."""
from __future__ import annotations

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, computed_field


# ----------------------------------------------------------------------------- candidate
class EvidenceSnippet(BaseModel):
    source: str
    text: str
    project: Optional[str] = None
    strength: Literal["strong", "partial"]

    @computed_field
    @property
    def score(self) -> float:
        return 1.0 if self.strength == "strong" else 0.6


class SkillEvidence(BaseModel):
    name: str
    category: str
    evidence_items: list[EvidenceSnippet] = Field(default_factory=list)

    @computed_field
    @property
    def detected(self) -> bool:
        return bool(self.evidence_items)

    @computed_field
    @property
    def evidence_strength(self) -> str:
        if any(item.strength == "strong" for item in self.evidence_items):
            return "strong"
        return "partial" if self.evidence_items else "missing"

    @computed_field
    @property
    def evidence(self) -> str:
        if not self.evidence_items:
            return ""
        return max(self.evidence_items, key=lambda item: item.score).text

    @computed_field
    @property
    def confidence(self) -> float:
        return max((item.score for item in self.evidence_items), default=0.0)

    @computed_field
    @property
    def mentions(self) -> int:
        return len(self.evidence_items)

    @computed_field
    @property
    def in_applied_context(self) -> bool:
        return any(
            item.strength == "strong" and item.source in ("project", "experience", "internship")
            for item in self.evidence_items
        )

    @computed_field
    @property
    def evidence_source(self) -> str:
        if not self.evidence_items:
            return "unknown"
        return max(self.evidence_items, key=lambda item: item.score).source
    


class ExperienceRecord(BaseModel):
    text: str
    source: str
    is_internship: bool = False


class Project(BaseModel):
    title: str
    description: str = ""
    skills: list[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    name: str = "Candidate"
    degree: Optional[str] = None
    college: Optional[str] = None
    graduation_year: Optional[int] = None
    education: list[str] = Field(default_factory=list)
    academic_performance: list[str] = Field(default_factory=list)
    skill_groups: dict[str, list[str]] = Field(default_factory=dict)
    skills: list[SkillEvidence] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    experience_records: list[ExperienceRecord] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    coursework: list[str] = Field(default_factory=list)
    years_experience: float = 0.0
    pii_redactions: int = 0
    security_flags: list[str] = Field(default_factory=list)

    @computed_field
    @property
    def experience(self) -> list[str]:
        return [record.text for record in self.experience_records]

    @computed_field
    @property
    def internships(self) -> list[str]:
        return [record.text for record in self.experience_records if record.is_internship]


# ----------------------------------------------------------------------------- job
class Requirement(BaseModel):
    skill: str
    category: str
    tier: str  # must_have | preferred | nice_to_have
    importance: str  # high | medium | low
    required: bool
    evidence: str = ""


class JobProfile(BaseModel):
    title: str = "Software Engineer"
    requirements: list[Requirement] = Field(default_factory=list)
    min_years_experience: Optional[float] = None
    degree: Optional[str] = None
    certifications: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    communication_required: bool = False
    security_flags: list[str] = Field(default_factory=list)


# ----------------------------------------------------------------------------- skill gap
class GapItem(BaseModel):
    skill: str
    tier: str
    weight: float
    status: str  # strong | partial | unverified | missing
    points: float
    candidate_confidence: float = 0.0
    reason: str


class GapReport(BaseModel):
    items: list[GapItem]
    technical_fit: float  # 0-100
    strongest: list[str]
    weakest: list[str]
    critical_missing: list[str]
    recommended_focus: list[str]
    score_explanation: str
    experience_note: str = ""


# ----------------------------------------------------------------------------- interview
class Difficulty(str, Enum):
    easy = "easy"
    medium = "medium"
    hard = "hard"


class Action(str, Enum):
    INITIAL = "initial"
    FOLLOW_UP = "follow_up"
    DIAGNOSTIC = "diagnostic"
    HARDER = "harder"
    NEXT_AREA = "next_area"
    FINISH = "finish"


class Slot(BaseModel):
    category: str  # fundamentals | dsa | project | job_specific | behavioral
    skill: str
    priority: float