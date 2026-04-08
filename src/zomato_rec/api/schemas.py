"""API request/response models (Phase 5 boundary)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RecommendRequest(BaseModel):
    location: str = Field(min_length=1, examples=["Delhi"])
    budget: Literal["low", "medium", "high"]
    cuisines: list[str] = Field(default_factory=list)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    notes: str | None = None


class RecommendationOut(BaseModel):
    id: str
    name: str
    cuisines: list[str]
    rating: float | None
    estimated_cost: float | None
    rank: int
    explanation: str


class RecommendMeta(BaseModel):
    total_matched: int
    truncated: bool
    llm_fallback: bool
    warnings: list[str] = Field(default_factory=list)


class RecommendAPIResponse(BaseModel):
    recommendations: list[RecommendationOut]
    summary: str | None = None
    message: str | None = Field(default=None, description="Human hint when list is empty")
    suggestions: list[str] = Field(default_factory=list)
    meta: RecommendMeta
