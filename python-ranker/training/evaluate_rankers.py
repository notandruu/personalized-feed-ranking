"""
Offline evaluation harness.
Compares recency, popularity, embedding, and hybrid rankers using
NDCG@10, MRR, Precision@10, and Recall@10.

Writes:
  reports/eval_metrics.json
  reports/eval_report.md
"""

import json
import math
import os
import random
import sys
from pathlib import Path

import numpy as np
import psycopg2

REPORTS_DIR = Path(os.getenv("REPORTS_DIR", "reports"))
MODEL_DIR = Path(os.getenv("MODEL_DIR", "models"))
K = 10
SEED = 42
MAX_TEST_USERS = 500
CANDIDATE_POOL = 200
POSITIVE_EVENTS = {"LIKE", "COMMENT", "SHARE"}


def get_conn():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "feedranker"),
        user=os.getenv("POSTGRES_USER", "feedranker"),
        password=os.getenv("POSTGRES_PASSWORD", "feedranker"),
    )


def load_data(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT i.user_id, i.content_id, i.event_type, i.occurred_at,
                   c.topic, c.created_at,
                   COALESCE(cf.popularity_score, 0) AS popularity_score,
                   COALESCE(cf.view_count, 0) AS view_count,
                   COALESCE(cf.like_count, 0) AS like_count,
                   COALESCE(cf.share_count, 0) AS share_count
            FROM interactions i
            JOIN content c ON i.content_id = c.id
            LEFT JOIN content_features cf ON i.content_id = cf.content_id
            ORDER BY i.occurred_at
        """)
        return cur.fetchall()


def load_user_topics(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT user_id, preferred_topic FROM user_features")
        return {row[0]: row[1] for row in cur.fetchall()}


def compute_age_hours(content_created_at, reference_time):
    delta = reference_time - content_created_at
    return max(delta.total_seconds() / 3600, 0.0)


def recency_score(age_hours: float, decay: float = 168.0) -> float:
    return math.exp(-age_hours / decay)


def popularity_score(pop: float, max_pop: float = 50000.0) -> float:
    return min(pop / max(max_pop, 1.0), 1.0)


def topic_affinity(preferred: str, content_topic: str) -> float:
    return 1.0 if preferred == content_topic else 0.0


def rank_recency(candidates: list[dict]) -> list[int]:
    scored = [(c["content_id"], c["age_hours"]) for c in candidates]
    ranked = sorted(scored, key=lambda x: x[1])  # lower age = higher score
    return [cid for cid, _ in ranked]


def rank_popularity(candidates: list[dict]) -> list[int]:
    scored = [(c["content_id"], c["popularity_score"]) for c in candidates]
    ranked = sorted(scored, key=lambda x: -x[1])
    return [cid for cid, _ in ranked]


def rank_embedding(user_id: int, candidates: list[dict], model) -> list[int]:
    content_ids = [c["content_id"] for c in candidates]
    scores = model.score_batch(user_id, content_ids)
    ranked = sorted(zip(content_ids, scores), key=lambda x: -x[1])
    return [cid for cid, _ in ranked]


def rank_hybrid(
    user_id: int,
    candidates: list[dict],
    model,
    preferred_topic: str,
    w_emb=0.55, w_pop=0.20, w_rec=0.15, w_top=0.10,
) -> list[int]:
    content_ids = [c["content_id"] for c in candidates]
    emb_scores = [1.0 / (1.0 + math.exp(-s)) for s in model.score_batch(user_id, content_ids)]

    scored = []
    for c, emb in zip(candidates, emb_scores):
        pop = popularity_score(c["popularity_score"])
        rec = recency_score(c["age_hours"])
        top = topic_affinity(preferred_topic, c["topic"])
        score = w_emb * emb + w_pop * pop + w_rec * rec + w_top * top
        scored.append((c["content_id"], score))

    ranked = sorted(scored, key=lambda x: -x[1])
    return [cid for cid, _ in ranked]


def evaluate(ranker_fn, test_users: dict, user_topics: dict, all_candidate_pool: list[dict]) -> dict:
    from training.metrics import ndcg_at_k, mrr, precision_at_k, recall_at_k

    ndcg_vals, mrr_vals, prec_vals, rec_vals = [], [], [], []

    for uid, true_positive_ids in test_users.items():
        true_set = set(true_positive_ids)

        # Build candidate pool: true positives + sampled negatives
        neg_pool = [c for c in all_candidate_pool if c["content_id"] not in true_set]
        neg_sample = random.sample(neg_pool, min(CANDIDATE_POOL, len(neg_pool)))
        pos_candidates = [c for c in all_candidate_pool if c["content_id"] in true_set]
        candidates = pos_candidates + neg_sample

        if not candidates:
            continue

        ranked_ids = ranker_fn(uid, candidates, user_topics.get(uid, "technology"))
        relevance = [1 if cid in true_set else 0 for cid in ranked_ids]

        ndcg_vals.append(ndcg_at_k(relevance, K))
        mrr_vals.append(mrr(relevance))
        prec_vals.append(precision_at_k(relevance, K))
        rec_vals.append(recall_at_k(relevance, len(true_set), K))

    return {
        "ndcg_at_10": round(float(np.mean(ndcg_vals)), 4) if ndcg_vals else 0.0,
        "mrr": round(float(np.mean(mrr_vals)), 4) if mrr_vals else 0.0,
        "precision_at_10": round(float(np.mean(prec_vals)), 4) if prec_vals else 0.0,
        "recall_at_10": round(float(np.mean(rec_vals)), 4) if rec_vals else 0.0,
    }


def main():
    random.seed(SEED)
    np.random.seed(SEED)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading data...")
    conn = get_conn()
    rows = load_data(conn)
    user_topics = load_user_topics(conn)
    conn.close()

    print(f"Loaded {len(rows)} interaction rows")

    # Reference time for age calculation
    from datetime import timezone
    ref_time = max(r[3] for r in rows)
    if ref_time.tzinfo is None:
        from datetime import datetime
        ref_time = ref_time.replace(tzinfo=timezone.utc)

    # Build candidate metadata pool
    content_meta: dict[int, dict] = {}
    for row in rows:
        cid = row[1]
        if cid not in content_meta:
            created_at = row[5]
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            content_meta[cid] = {
                "content_id": cid,
                "topic": row[4],
                "age_hours": compute_age_hours(created_at, ref_time),
                "popularity_score": float(row[6]),
                "view_count": int(row[7]),
                "like_count": int(row[8]),
                "share_count": int(row[9]),
            }

    # Chronological train/test split (80/20)
    positives = [r for r in rows if r[2] in POSITIVE_EVENTS]
    split = int(len(positives) * 0.8)
    test_rows = positives[split:]

    # Group test positives by user
    test_users: dict[int, list[int]] = {}
    for row in test_rows:
        uid, cid = row[0], row[1]
        test_users.setdefault(uid, []).append(cid)

    # Sample users for evaluation speed
    sampled_users = dict(random.sample(list(test_users.items()), min(MAX_TEST_USERS, len(test_users))))
    all_candidates = list(content_meta.values())

    print(f"Evaluating on {len(sampled_users)} test users, {len(all_candidates)} candidate content items")

    # Load embedding model
    model_path = MODEL_DIR / "embedding_ranker.pt"
    embedding_model = None
    if model_path.exists():
        import torch
        sys.path.insert(0, str(Path(__file__).parent.parent))
        from app.model import EmbeddingRanker
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)
        embedding_model = EmbeddingRanker(
            num_users=checkpoint["num_users"],
            num_content=checkpoint["num_content"],
            embedding_dim=checkpoint.get("embedding_dim", 64),
        )
        embedding_model.load_state_dict(checkpoint["model_state_dict"])
        embedding_model.eval()
        print(f"Loaded embedding model: {checkpoint.get('version')}")
    else:
        print("No trained model found — embedding ranker will return zero scores")
        sys.path.insert(0, str(Path(__file__).parent.parent))
        from app.model import EmbeddingRanker
        embedding_model = EmbeddingRanker(num_users=10000, num_content=50000)

    # Define ranker callables (uid, candidates, preferred_topic) -> ranked content IDs
    def recency_ranker(uid, candidates, preferred_topic):
        return rank_recency(candidates)

    def popularity_ranker(uid, candidates, preferred_topic):
        return rank_popularity(candidates)

    def embedding_ranker(uid, candidates, preferred_topic):
        return rank_embedding(uid, candidates, embedding_model)

    def hybrid_ranker(uid, candidates, preferred_topic):
        return rank_hybrid(uid, candidates, embedding_model, preferred_topic)

    rankers = {
        "Recency": recency_ranker,
        "Popularity": popularity_ranker,
        "Embedding": embedding_ranker,
        "Hybrid": hybrid_ranker,
    }

    results = {}
    for name, fn in rankers.items():
        print(f"Evaluating {name}...")
        metrics = evaluate(fn, sampled_users, user_topics, all_candidates)
        results[name] = metrics
        print(f"  {name}: NDCG@10={metrics['ndcg_at_10']}, MRR={metrics['mrr']}, "
              f"P@10={metrics['precision_at_10']}, R@10={metrics['recall_at_10']}")

    # Write JSON report
    metrics_path = REPORTS_DIR / "eval_metrics.json"
    with open(metrics_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Metrics written to {metrics_path}")

    # Write Markdown report
    report_path = REPORTS_DIR / "eval_report.md"
    with open(report_path, "w") as f:
        f.write("# Offline Evaluation Report\n\n")
        f.write(f"Evaluated on {len(sampled_users)} users, {len(all_candidates)} candidate items, K={K}\n\n")
        f.write("| Model | NDCG@10 | MRR | Precision@10 | Recall@10 |\n")
        f.write("|-------|--------:|----:|-------------:|----------:|\n")
        for name, metrics in results.items():
            f.write(
                f"| {name} | {metrics['ndcg_at_10']:.4f} | {metrics['mrr']:.4f} | "
                f"{metrics['precision_at_10']:.4f} | {metrics['recall_at_10']:.4f} |\n"
            )
        f.write("\n## Model Comparison\n\n")
        # Compute improvement of Hybrid over Recency
        if "Recency" in results and "Hybrid" in results:
            base = results["Recency"]["ndcg_at_10"]
            best = results["Hybrid"]["ndcg_at_10"]
            if base > 0:
                improvement = (best - base) / base * 100
                f.write(f"Hybrid improves NDCG@10 by **{improvement:.1f}%** over the Recency baseline.\n")

    print(f"Report written to {report_path}")


if __name__ == "__main__":
    main()
