"""
Trains a PyTorch embedding model from implicit feedback in PostgreSQL.
Saves artifact to MODEL_DIR/embedding_ranker.pt.
Prints final metrics as JSON on last stdout line.
"""

import json
import os
import random
from pathlib import Path

import numpy as np
import psycopg2
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset

MODEL_DIR = Path(os.getenv("MODEL_DIR", "models"))
EMBEDDING_DIM = 64
EPOCHS = 5
BATCH_SIZE = 2048
LR = 0.005
NEGATIVE_SAMPLES = 4  # negatives per positive
SEED = 42

POSITIVE_EVENTS = {"LIKE", "COMMENT", "SHARE"}
NEGATIVE_EVENTS = {"HIDE", "SKIP"}


def get_conn():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "feedranker"),
        user=os.getenv("POSTGRES_USER", "feedranker"),
        password=os.getenv("POSTGRES_PASSWORD", "feedranker"),
    )


def load_interactions(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT user_id, content_id, event_type
            FROM interactions
            ORDER BY occurred_at
        """)
        return cur.fetchall()


def load_counts(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM users")
        num_users = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM content")
        num_content = cur.fetchone()[0]
    return num_users, num_content


class ImplicitDataset(Dataset):
    def __init__(self, positives: list, all_content_ids: list, negatives_per_pos: int = 4):
        self.samples = []
        content_set = set(all_content_ids)
        pos_by_user: dict[int, set] = {}
        for uid, cid, _ in positives:
            pos_by_user.setdefault(uid, set()).add(cid)

        for uid, cid, _ in positives:
            self.samples.append((uid, cid, 1.0))
            # Sample negatives
            negs = 0
            attempts = 0
            while negs < negatives_per_pos and attempts < 50:
                neg_cid = random.choice(all_content_ids)
                if neg_cid not in pos_by_user.get(uid, set()):
                    self.samples.append((uid, neg_cid, 0.0))
                    negs += 1
                attempts += 1

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, idx):
        uid, cid, label = self.samples[idx]
        return (
            torch.tensor(uid, dtype=torch.long),
            torch.tensor(cid, dtype=torch.long),
            torch.tensor(label, dtype=torch.float),
        )


def train(model, loader, optimizer, criterion, device):
    model.train()
    total_loss = 0.0
    for user_ids, content_ids, labels in loader:
        user_ids, content_ids, labels = (
            user_ids.to(device), content_ids.to(device), labels.to(device)
        )
        optimizer.zero_grad()
        scores = model(user_ids, content_ids)
        loss = criterion(scores, labels)
        loss.backward()
        optimizer.step()
        total_loss += loss.item() * len(labels)
    return total_loss / len(loader.dataset)


def evaluate_model(model, test_positives, all_content_ids, num_users, k=10):
    """Quick NDCG@K, MRR, P@K, R@K estimation on test set."""
    from training.metrics import ndcg_at_k, mrr, precision_at_k, recall_at_k

    model.eval()
    # Group positives by user
    user_pos: dict[int, list[int]] = {}
    for uid, cid, _ in test_positives:
        user_pos.setdefault(uid, []).append(cid)

    ndcg_vals, mrr_vals, prec_vals, rec_vals = [], [], [], []

    sample_users = list(user_pos.keys())[:200]  # sample for speed
    for uid in sample_users:
        true_pos = set(user_pos[uid])
        # Sample candidates
        neg_sample = random.sample(
            [c for c in all_content_ids if c not in true_pos],
            min(100, len(all_content_ids) - len(true_pos))
        )
        candidates = list(true_pos) + neg_sample
        random.shuffle(candidates)

        with torch.no_grad():
            u_tensor = torch.tensor([uid] * len(candidates), dtype=torch.long)
            c_tensor = torch.tensor(candidates, dtype=torch.long)
            scores = model(u_tensor, c_tensor).tolist()

        ranked = [cid for cid, _ in sorted(zip(candidates, scores), key=lambda x: -x[1])]
        relevance = [1 if cid in true_pos else 0 for cid in ranked]

        ndcg_vals.append(ndcg_at_k(relevance, k))
        mrr_vals.append(mrr(relevance))
        prec_vals.append(precision_at_k(relevance, k))
        rec_vals.append(recall_at_k(relevance, len(true_pos), k))

    return {
        "ndcg_at_10": round(float(np.mean(ndcg_vals)), 4),
        "mrr": round(float(np.mean(mrr_vals)), 4),
        "precision_at_10": round(float(np.mean(prec_vals)), 4),
        "recall_at_10": round(float(np.mean(rec_vals)), 4),
    }


def main():
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading data from PostgreSQL...")
    conn = get_conn()
    rows = load_interactions(conn)
    num_users, num_content = load_counts(conn)
    conn.close()

    print(f"Loaded {len(rows)} interactions. Users: {num_users}, Content: {num_content}")

    # Filter positives and split chronologically (80/20)
    positives = [(uid, cid, etype) for uid, cid, etype in rows if etype in POSITIVE_EVENTS]
    split = int(len(positives) * 0.8)
    train_pos = positives[:split]
    test_pos = positives[split:]

    all_content_ids = list(range(1, num_content + 1))

    print(f"Train positives: {len(train_pos)}, Test positives: {len(test_pos)}")
    print("Building dataset...")
    dataset = ImplicitDataset(train_pos, all_content_ids, NEGATIVE_SAMPLES)
    loader = DataLoader(dataset, batch_size=BATCH_SIZE, shuffle=True, num_workers=0)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = nn.parallel.DataParallel(
        __import__("app.model", fromlist=["EmbeddingRanker"]).EmbeddingRanker(
            num_users, num_content, EMBEDDING_DIM
        )
    ).to(device) if torch.cuda.device_count() > 1 else \
        __import__("app.model", fromlist=["EmbeddingRanker"]).EmbeddingRanker(
            num_users, num_content, EMBEDDING_DIM
        ).to(device)

    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    criterion = nn.BCEWithLogitsLoss()

    print(f"Training on {device} for {EPOCHS} epochs...")
    for epoch in range(1, EPOCHS + 1):
        loss = train(model, loader, optimizer, criterion, device)
        print(f"  Epoch {epoch}/{EPOCHS} — loss: {loss:.4f}")

    print("Evaluating...")
    base_model = model.module if hasattr(model, "module") else model
    metrics = evaluate_model(base_model, test_pos, all_content_ids, num_users)
    print(f"  Metrics: {metrics}")

    artifact_path = MODEL_DIR / "embedding_ranker.pt"
    torch.save({
        "model_state_dict": base_model.state_dict(),
        "num_users": num_users,
        "num_content": num_content,
        "embedding_dim": EMBEDDING_DIM,
        "version": "embedding-v1",
        "metrics": metrics,
    }, artifact_path)
    print(f"Saved model to {artifact_path}")
    print(json.dumps(metrics))


if __name__ == "__main__":
    main()
