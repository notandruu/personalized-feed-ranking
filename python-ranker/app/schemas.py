from pydantic import BaseModel
from typing import Optional


class CandidateFeatures(BaseModel):
    content_id: int
    topic: str = "general"
    age_hours: float = 24.0
    popularity_score: float = 0.0
    view_count: int = 0
    like_count: int = 0
    share_count: int = 0


class ScoreRequest(BaseModel):
    user_id: int
    candidates: list[CandidateFeatures]


class ScoredItem(BaseModel):
    content_id: int
    score: float


class ScoreResponse(BaseModel):
    model_version: str
    scores: list[ScoredItem]


class TrainResponse(BaseModel):
    model_version: str
    artifact_path: str
    metrics: dict[str, float]


class HealthResponse(BaseModel):
    status: str
    model_loaded: bool
    model_version: Optional[str] = None
