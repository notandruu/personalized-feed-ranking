# Resume Proof

This document maps each resume bullet to concrete implementation evidence.

---

## Bullet 1

> Built an end-to-end **personalized feed ranking** backend that ingests user/content events with Kafka, materializes feature state in PostgreSQL and Redis, and serves recommendations through a Java API backed by a Python/PyTorch scoring service

| Claim | Evidence |
|-------|----------|
| Kafka event ingestion | `java-api/src/main/java/com/feedranker/events/` — Kafka producer + consumer |
| PostgreSQL feature materialization | `db/migrations/` — schema; `java-api/.../features/` — feature consumer |
| Redis feature store | `java-api/.../features/FeatureConsumer.java` — Redis online feature updates |
| Java API | `java-api/src/main/java/com/feedranker/api/` — REST endpoints |
| Python/PyTorch scoring | `python-ranker/app/scoring.py`, `python-ranker/app/model.py` |

**Reproduce:** `make up && make seed && curl http://localhost:8080/feed?user_id=1&limit=20`

---

## Bullet 2

> Implemented an offline evaluation harness comparing collaborative filtering, embedding, recency, and hybrid-rank baselines with **NDCG@10, MRR, Precision@K, and Recall@K** to quantify ranking quality

| Claim | Evidence |
|-------|----------|
| Evaluation harness | `python-ranker/training/evaluate_rankers.py` |
| Metrics implementation | `python-ranker/training/metrics.py` |
| NDCG@10, MRR, P@K, R@K | `reports/eval_metrics.json`, `reports/eval_report.md` |
| Multiple ranker comparison | Recency, Popularity, Embedding, Hybrid — all in `evaluate_rankers.py` |

**Reproduce:** `make evaluate` → check `reports/eval_report.md`

---

## Bullet 3

> Optimized the serving path with **Redis caching**, batched model inference, idempotent Kafka consumers, and Dockerized load tests to profile P95 latency, throughput, and failure recovery

| Claim | Evidence |
|-------|----------|
| Redis caching | `java-api/.../feed/FeedService.java` — cache check/write with TTL |
| Batched inference | `java-api/.../ranking/ScoringClient.java` — single HTTP call per feed request |
| Idempotent consumers | `java-api/.../events/EventConsumer.java` — Redis dedup + DB UNIQUE constraint |
| Dockerized load tests | `benchmarks/locustfile.py`, `docker-compose.yml` |
| P95 latency | `reports/performance_report.md` |
| Failure recovery | `reports/failure_recovery_report.md`, `scripts/failure_test.sh` |

**Reproduce:** `make load-test` → check `reports/performance_report.md`

---

## Failure Modes

| Scenario | Behavior | Test |
|----------|----------|------|
| Duplicate event `event_id` | Deduplicated via Redis key + DB UNIQUE; second write is no-op | `scripts/failure_test.sh` |
| Invalid event payload | Routed to `dead-letter-events` Kafka topic | `scripts/failure_test.sh` |
| Python scorer down | Java falls back to popularity+recency ranking | `scripts/failure_test.sh` |
| Redis unavailable | Java serves from PostgreSQL; marks `degraded: true` | `scripts/failure_test.sh` |
