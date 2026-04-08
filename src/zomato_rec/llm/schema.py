"""Pydantic shapes for LLM JSON and final recommendations."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RankedEntry(BaseModel):
    id: str
    explanation: str = ""


class LLMResponsePayload(BaseModel):
    summary: str | None = None
    ranked: list[RankedEntry] = Field(default_factory=list)


class RecommendationItem(BaseModel):
    id: str
    name: str
    cuisines: list[str] = Field(default_factory=list)
    rating: float | None = None
    estimated_cost: float | None = None
    rank: int = Field(ge=1)
    explanation: str


class RecommendResult(BaseModel):
    recommendations: list[RecommendationItem]
    summary: str | None = None
    llm_fallback: bool = False
