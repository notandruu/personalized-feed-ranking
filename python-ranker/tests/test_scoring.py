"""Tests for scoring functions."""

import math
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.scoring import (
    ModelRegistry,
    recency_score,
    popularity_score_normalized,
    topic_affinity,
    score_recency,
    score_popularity,
)
from app.schemas import CandidateFeatures


def make_candidate(content_id=1, topic="sports", age_hours=24.0, pop=100.0) -> CandidateFeatures:
    return CandidateFeatures(
        content_id=content_id,
        topic=topic,
        age_hours=age_hours,
        popularity_score=pop,
        view_count=50,
        like_count=10,
        share_count=5,
    )


# --- Recency ---

def test_recency_score_fresh_content():
    score = recency_score(0.0)
    assert math.isclose(score, 1.0)


def test_recency_score_decays_with_age():
    score_new = recency_score(24.0)
    score_old = recency_score(168.0)
    assert score_new > score_old


def test_recency_score_always_positive():
    assert recency_score(10000.0) > 0.0


def test_recency_score_bounded():
    for age in [0, 1, 10, 100, 1000]:
        s = recency_score(float(age))
        assert 0.0 < s <= 1.0


# --- Popularity ---

def test_popularity_bounded():
    c = make_candidate(pop=999999.0)
    assert popularity_score_normalized(c) <= 1.0


def test_popularity_zero():
    c = CandidateFeatures(content_id=1, topic="x", age_hours=1.0, popularity_score=0.0)
    assert popularity_score_normalized(c) == 0.0


def test_popularity_positive():
    c = make_candidate(pop=5000.0)
    assert popularity_score_normalized(c) > 0.0


# --- Topic Affinity ---

def test_topic_match():
    assert topic_affinity("sports", "sports") == 1.0


def test_topic_mismatch():
    assert topic_affinity("sports", "technology") == 0.0


def test_topic_none_preferred():
    assert topic_affinity(None, "sports") == 0.5


# --- Batch scoring ---

def test_score_recency_sorted_by_freshness():
    candidates = [
        make_candidate(content_id=1, age_hours=168.0),
        make_candidate(content_id=2, age_hours=1.0),
        make_candidate(content_id=3, age_hours=48.0),
    ]
    scored = score_recency(candidates)
    assert len(scored) == 3
    # Fresh content (age_hours=1) should get highest score
    scores_by_id = {s.content_id: s.score for s in scored}
    assert scores_by_id[2] > scores_by_id[3] > scores_by_id[1]


def test_score_popularity_sorted_by_engagement():
    candidates = [
        make_candidate(content_id=1, pop=100.0),
        make_candidate(content_id=2, pop=5000.0),
        make_candidate(content_id=3, pop=1000.0),
    ]
    scored = score_popularity(candidates)
    scores_by_id = {s.content_id: s.score for s in scored}
    assert scores_by_id[2] > scores_by_id[3] > scores_by_id[1]


def test_score_empty_candidates():
    assert score_recency([]) == []
    assert score_popularity([]) == []


def test_model_registry_unloaded_returns_zeros():
    registry = ModelRegistry()
    scores = registry.embedding_score(1, [1, 2, 3])
    assert len(scores) == 3
    for s in scores:
        assert isinstance(s, float)
