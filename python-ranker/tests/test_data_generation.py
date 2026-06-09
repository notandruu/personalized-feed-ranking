"""Tests for synthetic data generation."""

import random
import sys
import os
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../training"))

from generate_synthetic_data import (
    EVENT_WEIGHTS,
    generate_content,
    generate_interactions,
    generate_users,
)

VALID_EVENT_TYPES = set(EVENT_WEIGHTS.keys())


def test_users_generated():
    users = generate_users(100)
    assert len(users) == 100


def test_user_ids_unique():
    users = generate_users(500)
    ids = [u["id"] for u in users]
    assert len(ids) == len(set(ids))


def test_content_generated():
    content = generate_content(200, 100)
    assert len(content) == 200


def test_content_creator_ids_valid():
    num_users = 50
    content = generate_content(100, num_users)
    for c in content:
        assert 1 <= c["creator_id"] <= num_users


def test_content_topics_valid():
    from generate_synthetic_data import TOPICS
    content = generate_content(100, 50)
    for c in content:
        assert c["topic"] in TOPICS


def test_interactions_generated():
    random.seed(42)
    users = generate_users(100)
    content = generate_content(500, 100)
    interactions = generate_interactions(1000, users, content)
    assert len(interactions) == 1000


def test_interaction_event_ids_unique():
    random.seed(99)
    users = generate_users(50)
    content = generate_content(200, 50)
    interactions = generate_interactions(500, users, content)
    event_ids = [r["event_id"] for r in interactions]
    assert len(event_ids) == len(set(event_ids)), "event_id values must be unique"


def test_interaction_event_types_valid():
    random.seed(7)
    users = generate_users(50)
    content = generate_content(200, 50)
    interactions = generate_interactions(500, users, content)
    for r in interactions:
        assert r["event_type"] in VALID_EVENT_TYPES, f"Unknown event type: {r['event_type']}"


def test_interaction_weights_match_type():
    random.seed(13)
    users = generate_users(50)
    content = generate_content(200, 50)
    interactions = generate_interactions(300, users, content)
    for r in interactions:
        expected_weight = EVENT_WEIGHTS[r["event_type"]]
        assert r["event_weight"] == expected_weight


def test_interaction_user_ids_valid():
    random.seed(21)
    users = generate_users(100)
    content = generate_content(200, 100)
    interactions = generate_interactions(300, users, content)
    user_ids = {u["id"] for u in users}
    for r in interactions:
        assert r["user_id"] in user_ids


def test_interaction_content_ids_valid():
    random.seed(33)
    users = generate_users(100)
    content = generate_content(200, 100)
    interactions = generate_interactions(300, users, content)
    content_ids = {c["id"] for c in content}
    for r in interactions:
        assert r["content_id"] in content_ids


def test_event_ids_are_valid_uuids():
    random.seed(55)
    users = generate_users(50)
    content = generate_content(100, 50)
    interactions = generate_interactions(200, users, content)
    for r in interactions:
        uuid.UUID(r["event_id"])  # raises ValueError if invalid
