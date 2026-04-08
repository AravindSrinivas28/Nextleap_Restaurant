from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from zomato_rec import __version__
from zomato_rec.api.orchestrator import DataUnavailableError, run_recommendation
from zomato_rec.api.schemas import RecommendAPIResponse, RecommendRequest
from zomato_rec.config_loader import load_app_settings
from zomato_rec.observability import RequestIDMiddleware
from zomato_rec.paths import find_project_root
from zomato_rec.retrieve import distinct_city_labels

logger = logging.getLogger(__name__)


def _static_dir() -> Path:
    return find_project_root() / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv(find_project_root() / ".env")
    yield


app = FastAPI(title="Savor Pulse", version=__version__, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestIDMiddleware)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/v1/locations")
def list_locations() -> dict[str, list[str]]:
    """Distinct ``city`` / listed-area labels from the processed dataset for the UI."""
    settings = load_app_settings()
    try:
        locations = distinct_city_labels(settings)
    except FileNotFoundError as e:
        logger.error("Locations list unavailable: %s", e)
        raise HTTPException(
            status_code=503,
            detail={"code": "data_unavailable", "message": str(e)},
        ) from e
    return {"locations": locations}


@app.get("/api/v1/budget-bands")
def budget_bands() -> dict[str, dict[str, float]]:
    """Expose INR bands for UI helper copy."""
    s = load_app_settings()
    return {
        "low": {"min": s.budget_bands.low.min, "max": s.budget_bands.low.max},
        "medium": {"min": s.budget_bands.medium.min, "max": s.budget_bands.medium.max},
        "high": {"min": s.budget_bands.high.min, "max": s.budget_bands.high.max},
    }


@app.post("/api/v1/recommend", response_model=RecommendAPIResponse)
def post_recommend(body: RecommendRequest) -> RecommendAPIResponse:
    settings = load_app_settings()
    try:
        return run_recommendation(body, settings)
    except DataUnavailableError as e:
        logger.error("Data unavailable: %s", e)
        raise HTTPException(
            status_code=503,
            detail={"code": "data_unavailable", "message": str(e)},
        ) from e


@app.get("/")
def serve_index():
    index = _static_dir() / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=404, detail="UI not built: missing static/index.html")
    return FileResponse(index)


_sd = _static_dir()
if _sd.is_dir():
    app.mount("/static", StaticFiles(directory=str(_sd)), name="static")
