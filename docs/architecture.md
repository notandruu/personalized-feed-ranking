# Architecture

## System Overview

```mermaid
flowchart LR
    Client[Client / Load Test] --> JavaAPI[Java Spring Boot API :8080]

    JavaAPI --> Redis[(Redis Cache\nOnline Features)]
    JavaAPI --> Postgres[(PostgreSQL\nDurable Store)]
    JavaAPI --> Kafka[(Kafka\nuser-events)]

    Kafka --> FeatureConsumer[Java Kafka Consumer]
    FeatureConsumer --> Postgres
    FeatureConsumer --> Redis

    JavaAPI --> PythonScorer[Python FastAPI\nPyTorch Scorer :8000]
    PythonScorer --> ModelArtifact[Model Artifact\n.pt file]

    OfflineEval[Offline Evaluation\nHarness] --> Postgres
    OfflineEval --> ModelArtifact
    OfflineEval --> Reports[Eval Reports\nNDCG / MRR]
```

## Request Path (GET /feed)

1. Client calls `GET /feed?user_id=123&limit=20`
2. Java API checks Redis for `feed:{user_id}` cache key
3. **Cache hit** → return cached feed with `cache_hit: true`
4. **Cache miss** → fetch candidates from PostgreSQL/Redis (topic affinity, trending, recency)
5. Batch candidates to Python `/score` endpoint
6. Python returns scores per candidate
7. Java sorts, applies business rules, writes ranked result to Redis with TTL
8. Returns ranked feed

**Fallback**: if Python scorer is unavailable → fall back to popularity+recency hybrid scoring in Java.
**Degraded mode**: if Redis is unavailable → serve from PostgreSQL, mark `degraded: true`.

## Event Ingestion Path (POST /events)

1. Client posts event to `POST /events`
2. Java API validates payload, assigns `event_id` (UUID v4)
3. Event published to Kafka topic `user-events`
4. Java Kafka consumer reads event
5. Consumer checks `dedupe:event:{event_id}` in Redis — skip if already seen
6. Consumer writes `interactions` row to PostgreSQL (idempotent via `UNIQUE` on `event_id`)
7. Consumer updates `user_features` and `content_features` tables
8. Consumer updates Redis online feature keys and trending sorted sets
9. Invalid events → `dead-letter-events` topic

## Component Responsibilities

| Component | Role |
|-----------|------|
| **Java Spring Boot API** | REST gateway, Kafka producer, Redis cache, feed orchestration |
| **Java Kafka Consumer** | Event dedup, feature materialization, dead-letter routing |
| **Python FastAPI** | Model serving (recency/popularity/embedding/hybrid), training |
| **PostgreSQL** | Durable source of truth for users, content, interactions, features |
| **Redis** | Online feature store, feed cache, dedup keys, trending sorted sets |
| **Kafka** | Durable event bus (`user-events`, `feature-updates`, `dead-letter-events`) |

## Kafka Topics

| Topic | Partitions | Purpose |
|-------|-----------|---------|
| `user-events` | 3 | Raw user-content interaction events |
| `feature-updates` | 3 | Downstream feature update signals |
| `dead-letter-events` | 1 | Invalid / unprocessable events |

## Redis Key Schema

| Key Pattern | Type | Purpose | TTL |
|------------|------|---------|-----|
| `feed:{user_id}` | String (JSON) | Cached ranked feed | 5 min |
| `user_features:{user_id}` | Hash | Online user features | 1 hour |
| `content_features:{content_id}` | Hash | Online content features | 1 hour |
| `trending:global` | Sorted Set | Global popularity ranking | 15 min |
| `topic:{topic}:trending` | Sorted Set | Per-topic popularity | 15 min |
| `dedupe:event:{event_id}` | String | Idempotency key | 24 hours |
