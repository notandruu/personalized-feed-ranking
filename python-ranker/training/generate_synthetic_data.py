"""
Generates synthetic data for the feed ranking system.
Output: 10K users, 50K content, 500K interactions.
Writes to PostgreSQL and optionally CSV files.
"""

import argparse
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import psycopg2
from psycopg2.extras import execute_values

TOPICS = [
    "sports", "technology", "entertainment", "politics", "science",
    "health", "travel", "food", "finance", "gaming",
]

CONTENT_TYPES = ["article", "video", "image", "story"]

EVENT_TYPES = ["VIEW", "LIKE", "COMMENT", "SHARE", "HIDE", "SKIP"]
EVENT_WEIGHTS = {"VIEW": 1.0, "LIKE": 3.0, "COMMENT": 4.0, "SHARE": 5.0, "HIDE": -2.0, "SKIP": -0.5}

# Probability of each event given a user sees a piece of content
EVENT_PROBS = {
    "VIEW": 1.0,    # always view first (base)
    "LIKE": 0.15,
    "COMMENT": 0.05,
    "SHARE": 0.04,
    "HIDE": 0.03,
    "SKIP": 0.12,
}

USER_SEGMENTS = ["casual", "power", "lurker", "creator"]

NUM_USERS = 10_000
NUM_CONTENT = 50_000
NUM_INTERACTIONS = 500_000


def get_db_conn():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "feedranker"),
        user=os.getenv("POSTGRES_USER", "feedranker"),
        password=os.getenv("POSTGRES_PASSWORD", "feedranker"),
    )


def generate_users(n: int) -> list[dict]:
    users = []
    for i in range(1, n + 1):
        users.append({
            "id": i,
            "username": f"user_{i:05d}",
            "segment": random.choice(USER_SEGMENTS),
            "preferred_topic": random.choice(TOPICS),
            "created_at": datetime.now(timezone.utc) - timedelta(days=random.randint(1, 730)),
        })
    return users


def generate_content(n: int, num_users: int) -> list[dict]:
    content = []
    now = datetime.now(timezone.utc)
    for i in range(1, n + 1):
        age_days = random.expovariate(0.1)  # exponential — most content is recent
        age_days = min(age_days, 365)
        created_at = now - timedelta(days=age_days, hours=random.randint(0, 23))
        content.append({
            "id": i,
            "creator_id": random.randint(1, num_users),
            "content_type": random.choice(CONTENT_TYPES),
            "topic": random.choice(TOPICS),
            "title": f"Content item {i} about {random.choice(TOPICS)}",
            "created_at": created_at,
        })
    return content


def generate_interactions(
    n: int,
    users: list[dict],
    content: list[dict],
) -> list[dict]:
    """
    Simulate realistic interactions with topic affinity bias.
    Users interact more with their preferred topic.
    """
    user_topic_map = {u["id"]: u["preferred_topic"] for u in users}
    content_topic_map = {c["id"]: c["topic"] for c in content}
    content_ids = [c["id"] for c in content]
    user_ids = [u["id"] for u in users]

    interactions = []
    seen_event_ids = set()
    now = datetime.now(timezone.utc)

    for _ in range(n):
        user_id = random.choice(user_ids)
        preferred = user_topic_map[user_id]

        # 60% chance to interact with preferred topic content
        if random.random() < 0.6:
            topic_content = [c["id"] for c in content if c["topic"] == preferred]
            content_id = random.choice(topic_content) if topic_content else random.choice(content_ids)
        else:
            content_id = random.choice(content_ids)

        # Determine event type weighted by user engagement
        rand = random.random()
        if rand < EVENT_PROBS["SKIP"]:
            event_type = "SKIP"
        elif rand < EVENT_PROBS["SKIP"] + EVENT_PROBS["HIDE"]:
            event_type = "HIDE"
        elif rand < 0.20:
            event_type = "LIKE"
        elif rand < 0.25:
            event_type = "COMMENT"
        elif rand < 0.29:
            event_type = "SHARE"
        else:
            event_type = "VIEW"

        event_id = str(uuid.uuid4())
        while event_id in seen_event_ids:
            event_id = str(uuid.uuid4())
        seen_event_ids.add(event_id)

        occurred_at = now - timedelta(
            days=random.randint(0, 90),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59),
        )

        interactions.append({
            "event_id": event_id,
            "user_id": user_id,
            "content_id": content_id,
            "event_type": event_type,
            "event_weight": EVENT_WEIGHTS[event_type],
            "occurred_at": occurred_at,
        })

    return interactions


def compute_features(interactions: list[dict], num_content: int) -> dict:
    """Compute aggregate user and content features from interactions."""
    user_stats: dict[int, dict] = {}
    content_stats: dict[int, dict] = {}

    for row in interactions:
        uid = row["user_id"]
        cid = row["content_id"]
        etype = row["event_type"]

        if uid not in user_stats:
            user_stats[uid] = {"total_views": 0, "total_likes": 0, "total_shares": 0, "topic_counts": {}}
        if cid not in content_stats:
            content_stats[cid] = {"view_count": 0, "like_count": 0, "share_count": 0, "comment_count": 0}

        if etype == "VIEW":
            user_stats[uid]["total_views"] += 1
            content_stats[cid]["view_count"] += 1
        elif etype == "LIKE":
            user_stats[uid]["total_likes"] += 1
            content_stats[cid]["like_count"] += 1
        elif etype == "SHARE":
            user_stats[uid]["total_shares"] += 1
            content_stats[cid]["share_count"] += 1
        elif etype == "COMMENT":
            content_stats[cid]["comment_count"] += 1

    return user_stats, content_stats


def insert_users(conn, users: list[dict]) -> None:
    with conn.cursor() as cur:
        execute_values(
            cur,
            "INSERT INTO users (id, username, segment, created_at) VALUES %s ON CONFLICT (id) DO NOTHING",
            [(u["id"], u["username"], u["segment"], u["created_at"]) for u in users],
        )
        # Reset sequence
        cur.execute("SELECT setval('users_id_seq', %s)", (len(users),))
    conn.commit()


def insert_content(conn, content: list[dict]) -> None:
    with conn.cursor() as cur:
        execute_values(
            cur,
            "INSERT INTO content (id, creator_id, content_type, topic, title, created_at) VALUES %s ON CONFLICT (id) DO NOTHING",
            [(c["id"], c["creator_id"], c["content_type"], c["topic"], c["title"], c["created_at"]) for c in content],
            page_size=1000,
        )
        cur.execute("SELECT setval('content_id_seq', %s)", (len(content),))
    conn.commit()


def insert_interactions(conn, interactions: list[dict]) -> None:
    with conn.cursor() as cur:
        execute_values(
            cur,
            """INSERT INTO interactions (event_id, user_id, content_id, event_type, event_weight, occurred_at)
               VALUES %s ON CONFLICT (event_id) DO NOTHING""",
            [
                (r["event_id"], r["user_id"], r["content_id"], r["event_type"], r["event_weight"], r["occurred_at"])
                for r in interactions
            ],
            page_size=5000,
        )
    conn.commit()


def insert_user_features(conn, users: list[dict], user_stats: dict, user_topic_map: dict) -> None:
    rows = []
    for u in users:
        uid = u["id"]
        stats = user_stats.get(uid, {})
        rows.append((
            uid,
            stats.get("total_views", 0),
            stats.get("total_likes", 0),
            stats.get("total_shares", 0),
            user_topic_map.get(uid),
        ))
    with conn.cursor() as cur:
        execute_values(
            cur,
            """INSERT INTO user_features (user_id, total_views, total_likes, total_shares, preferred_topic)
               VALUES %s ON CONFLICT (user_id) DO UPDATE
               SET total_views = EXCLUDED.total_views,
                   total_likes = EXCLUDED.total_likes,
                   total_shares = EXCLUDED.total_shares,
                   preferred_topic = EXCLUDED.preferred_topic,
                   updated_at = NOW()""",
            rows,
            page_size=1000,
        )
    conn.commit()


def insert_content_features(conn, content: list[dict], content_stats: dict) -> None:
    now = datetime.now(timezone.utc)
    rows = []
    for c in content:
        cid = c["id"]
        stats = content_stats.get(cid, {})
        v = stats.get("view_count", 0)
        l = stats.get("like_count", 0)
        s = stats.get("share_count", 0)
        cm = stats.get("comment_count", 0)
        popularity = v * 1.0 + l * 3.0 + cm * 4.0 + s * 5.0
        age_hours = (now - c["created_at"].replace(tzinfo=timezone.utc)).total_seconds() / 3600
        recency = float(np.exp(-age_hours / 168.0))  # 1-week half-life
        rows.append((cid, v, l, s, cm, popularity, recency))
    with conn.cursor() as cur:
        execute_values(
            cur,
            """INSERT INTO content_features
               (content_id, view_count, like_count, share_count, comment_count, popularity_score, recency_score)
               VALUES %s ON CONFLICT (content_id) DO UPDATE
               SET view_count = EXCLUDED.view_count,
                   like_count = EXCLUDED.like_count,
                   share_count = EXCLUDED.share_count,
                   comment_count = EXCLUDED.comment_count,
                   popularity_score = EXCLUDED.popularity_score,
                   recency_score = EXCLUDED.recency_score,
                   updated_at = NOW()""",
            rows,
            page_size=2000,
        )
    conn.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--users", type=int, default=NUM_USERS)
    parser.add_argument("--content", type=int, default=NUM_CONTENT)
    parser.add_argument("--interactions", type=int, default=NUM_INTERACTIONS)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)

    print(f"Generating {args.users} users...")
    users = generate_users(args.users)

    print(f"Generating {args.content} content items...")
    content = generate_content(args.content, args.users)

    print(f"Generating {args.interactions} interactions...")
    interactions = generate_interactions(args.interactions, users, content)

    print("Computing features...")
    user_stats, content_stats = compute_features(interactions, args.content)
    user_topic_map = {u["id"]: u["preferred_topic"] for u in users}

    print("Connecting to database...")
    conn = get_db_conn()

    print("Inserting users...")
    insert_users(conn, users)

    print("Inserting content...")
    insert_content(conn, content)

    print("Inserting interactions...")
    insert_interactions(conn, interactions)

    print("Inserting user features...")
    insert_user_features(conn, users, user_stats, user_topic_map)

    print("Inserting content features...")
    insert_content_features(conn, content, content_stats)

    conn.close()
    print("Done. Seed data loaded successfully.")


if __name__ == "__main__":
    main()
