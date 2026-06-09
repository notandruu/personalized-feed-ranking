# CLAUDE.md — Personalized Feed Ranking System

## Project Goal

A Meta SWE-oriented personalized feed ranking system demonstrating Java, Python, Kafka, Redis, PostgreSQL, PyTorch, Docker, ranking evaluation, caching, idempotent consumers, and load testing.

## Rules

- Build incrementally. One phase at a time.
- Do not fake metrics. Generate them from the evaluation harness.
- Every phase must include tests.
- Prefer simple, readable production-quality code over clever abstractions.
- Keep APIs documented in docs/api.md.
- Maintain README.md, docs/architecture.md, and docs/resume-proof.md as the project evolves.
- After every major change, run relevant tests and summarize what changed.

## Phase Status

- [x] Phase 1: Scaffold repo and Docker Compose
- [x] Phase 2: Database schema and seed data
- [x] Phase 3: Java API basic endpoints
- [x] Phase 4: Kafka consumer and feature materialization
- [x] Phase 5: Python scoring service
- [x] Phase 6: Offline evaluation harness
- [x] Phase 7: Optimized serving path (Redis cache, fallback, degraded mode)
- [x] Phase 8: Load testing (Locust)
- [x] Phase 9: Failure recovery tests
- [ ] Phase 10: Final polish and resume proof

## Key Files

| File | Purpose |
|------|---------|
| `docker-compose.yml` | Full local stack |
| `Makefile` | Developer commands |
| `java-api/` | Spring Boot API |
| `python-ranker/` | FastAPI + PyTorch |
| `db/migrations/` | PostgreSQL schema |
| `benchmarks/locustfile.py` | Load test |
| `reports/` | Eval and perf reports |
| `scripts/` | Shell automation |

## Commands

```bash
make up          # start all Docker services
make seed        # load synthetic data
make train       # train PyTorch model
make evaluate    # run offline evaluation
make load-test   # run Locust benchmark
make failure-test # run failure recovery tests
make test        # run all unit/integration tests
```

## Architecture Summary

Client → Java API → Redis (cache) → Python Scorer → ranked feed
               ↓ Kafka ↓
         Java Consumer → PostgreSQL + Redis (features)
