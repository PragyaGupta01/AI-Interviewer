"""Strict schemas for untrusted model output."""
from pydantic import BaseModel, Field, ConfigDict

class EvaluationOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    correctness: float = Field(ge=0, le=10)
    depth: float = Field(ge=0, le=10)
    reasoning: float = Field(ge=0, le=10)
    relevance: float = Field(ge=0, le=10)
    completeness: float = Field(ge=0, le=10)
    practical: float = Field(ge=0, le=10)
    strengths: list[str] = Field(default_factory=list, max_length=8)
    missing_concepts: list[str] = Field(default_factory=list, max_length=12)
    feedback: str = Field(default="", max_length=1200)

class GeneratedQuestion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    question: str = Field(min_length=8, max_length=700)
    skill: str = Field(min_length=1, max_length=100)
    difficulty: str = Field(pattern="^(easy|medium|hard)$")
    reason: str = Field(default="", max_length=500)

class RoleRequirements(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str = Field(min_length=2, max_length=120)
    must_have: list[str] = Field(default_factory=list, max_length=30)
    preferred: list[str] = Field(default_factory=list, max_length=30)
    nice_to_have: list[str] = Field(default_factory=list, max_length=30)
    responsibilities: list[str] = Field(default_factory=list, max_length=12)
