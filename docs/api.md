# API Reference

Base URL: `http://localhost:8080`

## Java API

### GET /health

Returns the health status of all dependent services.

**Response:**
```json
{
  "status": "ok",
  "postgres": "ok",
  "redis": "ok",
  "kafka": "ok",
  "scorer": "ok"
}
```

---

### POST /events

Ingest a user-content interaction event.

**Request:**
```json
{
  "user_id": 123,
  "content_id": 456,
  "event_type": "LIKE"
}
```

Supported `event_type` values and weights:

| Type | Weight |
|------|--------|
| `VIEW` | 1.0 |
| `LIKE` | 3.0 |
| `COMMENT` | 4.0 |
| `SHARE` | 5.0 |
| `HIDE` | -2.0 |
| `SKIP` | -0.5 |

**Response:**
```json
{
  "event_id": "7ec2e4b7-8fd1-4c77-a7b4-7c83729d6f52",
  "status": "accepted"
}
```

---

### GET /feed

Get a personalized ranked feed for a user.

**Query Parameters:**
- `user_id` (required): User ID
- `limit` (optional, default 20): Number of items to return

**Response:**
```json
{
  "user_id": 123,
  "model_version": "hybrid-v1",
  "cache_hit": false,
  "degraded": false,
  "items": [
    {
      "content_id": 456,
      "score": 0.927,
      "reason": "embedding+topic+popularity"
    }
  ]
}
```

---

### POST /admin/retrain

Trigger model retraining.

**Response:**
```json
{
  "status": "training_started",
  "message": "Model training initiated"
}
```

---

## Python Scoring Service

Base URL: `http://localhost:8000`

### GET /health

```json
{"status": "ok", "model_loaded": true}
```

---

### POST /score

Score a batch of candidates for a user.

**Request:**
```json
{
  "user_id": 123,
  "candidates": [
    {
      "content_id": 456,
      "topic": "sports",
      "age_hours": 2.5,
      "popularity_score": 0.82,
      "view_count": 1200,
      "like_count": 340,
      "share_count": 87
    }
  ]
}
```

**Response:**
```json
{
  "model_version": "hybrid-v1",
  "scores": [
    {
      "content_id": 456,
      "score": 0.927
    }
  ]
}
```

---

### POST /train

Train (or retrain) the embedding and hybrid models.

**Response:**
```json
{
  "model_version": "embedding-v1",
  "artifact_path": "models/embedding-v1.pt",
  "metrics": {
    "ndcg_at_10": 0.41,
    "mrr": 0.32,
    "precision_at_10": 0.18,
    "recall_at_10": 0.24
  }
}
```
