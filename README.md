# Personalized Feed Ranking System

A production-style feed ranking backend with Java, Kafka, Redis, PostgreSQL, and Python/PyTorch. The system ingests user-content events, materializes online features, serves personalized recommendations, evaluates ranking models with NDCG/MRR/Precision/Recall, and benchmarks P95 latency under Dockerized load tests.

---

## Architecture

```
Client / Load Test
       │
       ▼
Java Spring Boot API (:8080)
  ├── GET /feed?user_id=123&limit=20
  │     ├── 1. Check Redis cache  (feed:{user_id})
  │     ├── 2. Cache miss → fetch candidates (PostgreSQL + Redis trending)
  │     ├── 3. Batch score via Python /score
  │     ├── 4. Sort, cache result → return ranked feed
  │     └── Fallbacks: scorer down → popularity+recency; Redis down → degraded mode
  │
  ├── POST /events
  │     └── Publish to Kafka user-events
  │
  └── GET /health → checks Postgres, Redis, Kafka, Scorer

Kafka Consumer (Java, same process)
  └── user-events
        ├── Redis dedup check (dedupe:event:{uuid})
        ├── PostgreSQL interactions (UNIQUE on event_id)
        ├── Upsert user_features / content_features
        ├── Update Redis trending sorted sets
        └── [invalid] → dead-letter-events

Python FastAPI Scoring Service (:8000)
  ├── POST /score  → hybrid rank (0.55·embedding + 0.20·pop + 0.15·recency + 0.10·topic)
  └── POST /train  → train PyTorch embeddings from PostgreSQL, save .pt artifact
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| API | Java 21, Spring Boot 3, Spring Kafka, Spring Data JDBC |
| ML Service | Python 3.11, FastAPI, PyTorch, NumPy, scikit-learn |
| Event Streaming | Apache Kafka (3 partitions, dead-letter topic) |
| Durable Store | PostgreSQL 16 |
| Online Cache | Redis 7 (feed cache, dedup keys, trending sorted sets) |
| Load Testing | Locust |
| Infra | Docker, Docker Compose |

---

## Quick Start

```bash
git clone https://github.com/notandruu/personalized-feed-ranking.git
cd personalized-feed-ranking
cp .env.example .env

make up        # start all Docker services (Postgres, Redis, Kafka, Java API, Python scorer)
make seed      # generate 10K users, 50K content, 500K interactions → PostgreSQL
make train     # train PyTorch embedding model → models/embedding_ranker.pt
make evaluate  # run offline evaluation → reports/eval_report.md
make load-test # Locust benchmark → reports/performance_report.md
```

---

## API Examples

**Get personalized feed:**
```bash
curl "http://localhost:8080/feed?user_id=1&limit=20"
```
```json
{
  "userId": 1,
  "modelVersion": "hybrid-v1",
  "cacheHit": false,
  "degraded": false,
  "scorerAvailable": true,
  "items": [
    {"contentId": 4821, "score": 0.847, "reason": "embedding+topic+popularity"},
    {"contentId": 1203, "score": 0.791, "reason": "embedding+topic+popularity"}
  ]
}
```

**Post an interaction event:**
```bash
curl -X POST http://localhost:8080/events \
  -H "Content-Type: application/json" \
  -d '{"user_id": 1, "content_id": 4821, "event_type": "LIKE"}'
```
```json
{"eventId": "7ec2e4b7-8fd1-4c77-a7b4-7c83729d6f52", "status": "accepted"}
```

**Health check:**
```bash
curl http://localhost:8080/health
```
```json
{"status": "ok", "postgres": "ok", "redis": "ok", "kafka": "ok", "scorer": "ok"}
```

**Trigger model retraining:**
```bash
curl -X POST http://localhost:8080/admin/retrain
```

---

## Ranking Models

| Model | Description |
|-------|-------------|
| **Recency** | `exp(-age_hours / 168)` — decays with 1-week half-life |
| **Popularity** | `views×1 + likes×3 + comments×4 + shares×5 - hides×2` |
| **Embedding** | PyTorch dot-product embeddings, trained on implicit positive feedback (LIKE/COMMENT/SHARE) with negative sampling |
| **Hybrid** | `0.55·embedding + 0.20·popularity + 0.15·recency + 0.10·topic_affinity` — default production model |

---

## Evaluation Results

Run `make evaluate` to reproduce. See [`reports/eval_report.md`](reports/eval_report.md).

| Model | NDCG@10 | MRR | Precision@10 | Recall@10 |
|-------|--------:|----:|-------------:|----------:|
| Recency | — | — | — | — |
| Popularity | — | — | — | — |
| Embedding | — | — | — | — |
| Hybrid | — | — | — | — |

*(Run `make evaluate` to populate with real measured results)*

---

## Performance Results

Run `make load-test` to reproduce. See [`reports/performance_report.md`](reports/performance_report.md).

| Workload | RPS | P50 | P95 | P99 | Errors |
|----------|----:|----:|----:|----:|-------:|
| Feed read (50 users, 60s) | — | — | — | — | — |
| Mixed 80/20 (50 users, 60s) | — | — | — | — | — |

*(Run `make load-test` to populate)*

---

## Failure Recovery

| Failure | Behavior | Reproduced by |
|---------|----------|--------------|
| Duplicate event `event_id` | Deduplicated — Redis key + DB UNIQUE constraint | `make failure-test` |
| Invalid event payload | HTTP 400 + routed to `dead-letter-events` topic | `make failure-test` |
| Python scorer container down | Java falls back to popularity+recency ranking | `make failure-test` |
| Redis unavailable | Java serves from PostgreSQL; `degraded: true` in response | `make failure-test` |

---

## Dataset

| Entity | Count |
|--------|------:|
| Users | 10,000 |
| Content items | 50,000 |
| Interaction events | 500,000 |
| Event types | VIEW, LIKE, COMMENT, SHARE, HIDE, SKIP |
| Topics | sports, technology, entertainment, politics, science, health, travel, food, finance, gaming |

---

## Project Structure

```
personalized-feed-ranking/
├── java-api/                       # Spring Boot API + Kafka consumer
│   └── src/main/java/com/feedranker/
│       ├── api/                    # REST controllers, request/response models
│       ├── events/                 # Kafka producer, consumer, idempotency
│       ├── features/               # Feature materialization (Postgres + Redis)
│       ├── feed/                   # Feed generation, caching, fallback
│       ├── ranking/                # Python scorer HTTP client
│       └── health/                 # Dependency health checks
├── python-ranker/
│   ├── app/                        # FastAPI scoring service
│   │   ├── model.py                # PyTorch EmbeddingRanker
│   │   └── scoring.py              # Recency, popularity, embedding, hybrid scorers
│   └── training/
│       ├── generate_synthetic_data.py
│       ├── train_embedding_model.py
│       ├── evaluate_rankers.py     # NDCG/MRR/P@K/R@K evaluation harness
│       └── metrics.py              # Metric implementations
├── db/migrations/                  # PostgreSQL schema
├── benchmarks/locustfile.py        # Load test user classes
├── scripts/                        # seed, train, evaluate, load_test, failure_test
├── reports/                        # Generated eval and perf reports
└── docs/                           # Architecture, API reference, resume proof
```

---

## Make Commands

```bash
make up           # start all Docker services
make down         # stop and remove volumes
make seed         # load synthetic data into PostgreSQL
make train        # train PyTorch model
make evaluate     # run offline evaluation
make load-test    # run Locust benchmark
make failure-test # run failure recovery tests
make test         # run Java + Python unit tests
make report       # evaluate + load-test combined
make logs         # stream all service logs
make health       # show /health endpoint
```

---

## Resume Context

Built to demonstrate Meta SWE internship-relevant skills:
- **Java at scale**: Spring Boot, Kafka producer/consumer, Redis, JDBC, Testcontainers
- **Feed ranking**: candidate generation, 4 ranking models, NDCG/MRR offline evaluation
- **Production patterns**: idempotent Kafka consumers, dead-letter queues, cache fallback, degraded mode
- **ML engineering**: PyTorch implicit feedback training, batch inference, model artifact management
- **Performance**: Redis caching, batched scoring, P95 load testing

See [`docs/resume-proof.md`](docs/resume-proof.md) for file-by-file evidence mapping.
