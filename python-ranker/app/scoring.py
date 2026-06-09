"""
Scoring logic: recency, popularity, embedding, and hybrid rankers.
The ModelRegistry is a singleton loaded once at startup.
"""

import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import torch

from app.model import EmbeddingRanker
from app.schemas import CandidateFeatures, ScoredItem

MODEL_DIR = Path(os.getenv("MODEL_DIR", "models"))
MODEL_PATH = MODEL_DIR / "embedding_ranker.pt"

# Hybrid weights (must sum to 1.0)
W_EMBEDDING = 0.55
W_POPULARITY = 0.20
W_RECENCY = 0.15
W_TOPIC = 0.10

RECENCY_DECAY_HOURS = 168.0  # 1-week half-life


@dataclass
class ModelState:
    model: EmbeddingRanker
    num_users: int
    num_content: int
    version: str


class ModelRegistry:
    """Thread-safe singleton for the trained embedding model."""

    _instance: Optional["ModelRegistry"] = None

    def __init__(self):
        self._state: Optional[ModelState] = None

    @classmethod
    def get(cls) -> "ModelRegistry":
        if cls._instance is None:
            cls._instance = ModelRegistry()
        return cls._instance

    def load(self, path: Path = MODEL_PATH) -> bool:
        if not path.exists():
            return False
        try:
            checkpoint = torch.load(path, map_location="cpu", weights_only=False)
            model = EmbeddingRanker(
                num_users=checkpoint["num_users"],
                num_content=checkpoint["num_content"],
                embedding_dim=checkpoint.get("embedding_dim", 64),
            )
            model.load_state_dict(checkpoint["model_state_dict"])
            model.eval()
            self._state = ModelState(
                model=model,
                num_users=checkpoint["num_users"],
                num_content=checkpoint["num_content"],
                version=checkpoint.get("version", "embedding-v1"),
            )
            return True
        except Exception as e:
            print(f"Failed to load model: {e}")
            return False

    @property
    def loaded(self) -> bool:
        return self._state is not None

    @property
    def version(self) -> Optional[str]:
        return self._state.version if self._state else None

    def embedding_score(self, user_id: int, content_ids: list[int]) -> list[float]:
        if self._state is None:
            return [0.0] * len(content_ids)
        # Clamp IDs to valid range
        safe_user = min(user_id, self._state.num_users)
        safe_contents = [min(cid, self._state.num_content) for cid in content_ids]
        raw = self._state.model.score_batch(safe_user, safe_contents)
        return _sigmoid(raw)


def recency_score(age_hours: float) -> float:
    return math.exp(-age_hours / RECENCY_DECAY_HOURS)


def popularity_score_normalized(candidate: CandidateFeatures, max_pop: float = 50000.0) -> float:
    raw = (
        candidate.view_count * 1.0
        + candidate.like_count * 3.0
        + candidate.share_count * 5.0
        + candidate.popularity_score
    )
    return min(raw / max(max_pop, 1.0), 1.0)


def topic_affinity(user_preferred_topic: Optional[str], content_topic: str) -> float:
    if user_preferred_topic is None:
        return 0.5
    return 1.0 if user_preferred_topic == content_topic else 0.0


def score_recency(candidates: list[CandidateFeatures]) -> list[ScoredItem]:
    return [
        ScoredItem(content_id=c.content_id, score=recency_score(c.age_hours))
        for c in candidates
    ]


def score_popularity(candidates: list[CandidateFeatures]) -> list[ScoredItem]:
    return [
        ScoredItem(content_id=c.content_id, score=popularity_score_normalized(c))
        for c in candidates
    ]


def score_embedding(
    user_id: int, candidates: list[CandidateFeatures], registry: ModelRegistry
) -> list[ScoredItem]:
    content_ids = [c.content_id for c in candidates]
    scores = registry.embedding_score(user_id, content_ids)
    return [
        ScoredItem(content_id=cid, score=s)
        for cid, s in zip(content_ids, scores)
    ]


def score_hybrid(
    user_id: int,
    candidates: list[CandidateFeatures],
    registry: ModelRegistry,
    user_preferred_topic: Optional[str] = None,
) -> list[ScoredItem]:
    content_ids = [c.content_id for c in candidates]
    emb_scores = registry.embedding_score(user_id, content_ids)

    results = []
    for c, emb in zip(candidates, emb_scores):
        pop = popularity_score_normalized(c)
        rec = recency_score(c.age_hours)
        top = topic_affinity(user_preferred_topic, c.topic)
        hybrid = W_EMBEDDING * emb + W_POPULARITY * pop + W_RECENCY * rec + W_TOPIC * top
        results.append(ScoredItem(content_id=c.content_id, score=hybrid))

    return results


def _sigmoid(values: list[float]) -> list[float]:
    return [1.0 / (1.0 + math.exp(-v)) for v in values]
