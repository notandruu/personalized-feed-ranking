"""
Unit tests for ranking metrics with known expected values.
"""

import math
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../training"))

from metrics import ndcg_at_k, mrr, precision_at_k, recall_at_k, dcg_at_k, ideal_dcg_at_k


# --- DCG ---

def test_dcg_perfect_rank():
    # One relevant item at position 1: DCG = 1 / log2(2) = 1.0
    assert math.isclose(dcg_at_k([1, 0, 0], 3), 1.0)


def test_dcg_relevant_at_position2():
    # Relevant item at position 2: 1 / log2(3) ≈ 0.631
    assert math.isclose(dcg_at_k([0, 1, 0], 3), 1.0 / math.log2(3), rel_tol=1e-6)


def test_dcg_no_relevant():
    assert dcg_at_k([0, 0, 0], 3) == 0.0


def test_dcg_k_truncation():
    # Only top-2 items matter with k=2
    assert dcg_at_k([0, 0, 1], 2) == 0.0


# --- NDCG ---

def test_ndcg_perfect_ranking():
    # [1, 0, 0] — relevant item at top → NDCG = 1.0
    assert math.isclose(ndcg_at_k([1, 0, 0], 3), 1.0)


def test_ndcg_worst_ranking():
    # [0, 0, 1] with one relevant item → NDCG < 1.0
    ndcg = ndcg_at_k([0, 0, 1], 3)
    assert 0.0 < ndcg < 1.0


def test_ndcg_no_relevant_items():
    assert ndcg_at_k([0, 0, 0], 3) == 0.0


def test_ndcg_two_relevant_perfect():
    # [1, 1, 0] — both relevant at top → NDCG = 1.0
    assert math.isclose(ndcg_at_k([1, 1, 0], 3), 1.0)


def test_ndcg_at_1():
    assert math.isclose(ndcg_at_k([1], 1), 1.0)
    assert ndcg_at_k([0], 1) == 0.0


# --- MRR ---

def test_mrr_first_position():
    assert math.isclose(mrr([1, 0, 0]), 1.0)


def test_mrr_second_position():
    assert math.isclose(mrr([0, 1, 0]), 0.5)


def test_mrr_third_position():
    assert math.isclose(mrr([0, 0, 1]), 1.0 / 3.0)


def test_mrr_no_relevant():
    assert mrr([0, 0, 0]) == 0.0


def test_mrr_first_hit_wins():
    # First relevant item determines MRR, even if more come later
    assert math.isclose(mrr([0, 1, 1]), 0.5)


# --- Precision@K ---

def test_precision_all_relevant():
    assert math.isclose(precision_at_k([1, 1, 1], 3), 1.0)


def test_precision_none_relevant():
    assert precision_at_k([0, 0, 0], 3) == 0.0


def test_precision_half_relevant():
    assert math.isclose(precision_at_k([1, 0, 1, 0], 4), 0.5)


def test_precision_k_truncation():
    # Only top 2 items for k=2: [1, 0] → P@2 = 0.5
    assert math.isclose(precision_at_k([1, 0, 1, 1], 2), 0.5)


def test_precision_at_zero_k():
    assert precision_at_k([1, 0, 1], 0) == 0.0


# --- Recall@K ---

def test_recall_all_captured():
    # 2 relevant, top-2 have both → Recall@2 = 1.0
    assert math.isclose(recall_at_k([1, 1, 0], 2, 2), 1.0)


def test_recall_none_captured():
    assert recall_at_k([0, 0, 1], 1, 2) == 0.0


def test_recall_partial():
    # 2 relevant, captured 1 in top-3 → Recall@3 = 0.5
    assert math.isclose(recall_at_k([0, 1, 0, 1], 2, 3), 0.5)


def test_recall_zero_relevant():
    assert recall_at_k([1, 1, 1], 3, 0) == 0.0
