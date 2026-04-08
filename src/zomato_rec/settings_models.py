from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class PathsConfig(BaseModel):
    raw_cache_dir: str = Field(description="HF / raw download cache under project root")
    processed_parquet_path: str = Field(description="Cleaned restaurants Parquet path")


class BudgetRange(BaseModel):
    min: float = Field(ge=0)
    max: float = Field(ge=0)

    @model_validator(mode="after")
    def max_gte_min(self):
        if self.max < self.min:
            raise ValueError("budget band max must be >= min")
        return self


class BudgetBandsConfig(BaseModel):
    low: BudgetRange
    medium: BudgetRange
    high: BudgetRange


class RetrievalConfig(BaseModel):
    max_shortlist: int = Field(ge=1, le=500)
    min_results_warn: int = Field(ge=0)


class LLMConfig(BaseModel):
    model: str
    temperature: float = Field(ge=0, le=2)
    max_output_tokens: int = Field(ge=64, le=32000)
    timeout_sec: float = Field(ge=1, le=600)
    max_retries: int = Field(ge=0, le=5)
    base_url: str | None = None
    api_key: str | None = Field(
        default=None,
        description="Set via GROQ_API_KEY env (.env); LLM_API_KEY / OPENAI_API_KEY accepted as aliases",
    )
    top_k: int = Field(default=5, ge=1, le=20, description="Max recommendations after LLM rank")
    notes_max_chars: int = Field(default=200, ge=0, le=4000, description="Truncate user notes in prompt")


class FeaturesConfig(BaseModel):
    keyword_filter_on_notes: bool = False


class AppSettings(BaseModel):
    paths: PathsConfig
    budget_bands: BudgetBandsConfig
    retrieval: RetrievalConfig
    llm: LLMConfig
    features: FeaturesConfig
