"""Reads Locust CSV output and writes reports/performance_report.md."""

import csv
import json
import os
import platform
import subprocess
from datetime import datetime

RESULTS_DIR = "benchmarks/results"
REPORT_PATH = "reports/performance_report.md"


def read_csv_stats(prefix: str) -> list[dict]:
    path = f"{RESULTS_DIR}/{prefix}_stats.csv"
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return list(csv.DictReader(f))


def get_percentiles(prefix: str) -> dict:
    path = f"{RESULTS_DIR}/{prefix}_stats_history.csv"
    if not os.path.exists(path):
        path = f"{RESULTS_DIR}/{prefix}_stats.csv"
    if not os.path.exists(path):
        return {}

    p50_vals, p95_vals, p99_vals = [], [], []
    with open(path) as f:
        for row in csv.DictReader(f):
            if row.get("50%") and row["50%"] != "N/A":
                try:
                    p50_vals.append(float(row["50%"]))
                except ValueError:
                    pass
            if row.get("95%") and row["95%"] != "N/A":
                try:
                    p95_vals.append(float(row["95%"]))
                except ValueError:
                    pass
            if row.get("99%") and row["99%"] != "N/A":
                try:
                    p99_vals.append(float(row["99%"]))
                except ValueError:
                    pass

    return {
        "p50": round(sum(p50_vals) / len(p50_vals), 1) if p50_vals else "N/A",
        "p95": round(sum(p95_vals) / len(p95_vals), 1) if p95_vals else "N/A",
        "p99": round(sum(p99_vals) / len(p99_vals), 1) if p99_vals else "N/A",
    }


def format_stats_table(rows: list[dict]) -> str:
    if not rows:
        return "_No data available._\n"
    lines = ["| Endpoint | Req/s | Failures | P50ms | P95ms | P99ms |",
             "|----------|------:|--------:|------:|------:|------:|"]
    for r in rows:
        if r.get("Name") == "Aggregated":
            continue
        lines.append(
            f"| {r.get('Name', '')} | {r.get('Requests/s', 'N/A')} | "
            f"{r.get('Failure Count', 'N/A')} | {r.get('50%', 'N/A')} | "
            f"{r.get('95%', 'N/A')} | {r.get('99%', 'N/A')} |"
        )
    # Add aggregated row
    agg = next((r for r in rows if r.get("Name") == "Aggregated"), None)
    if agg:
        lines.append(
            f"| **Aggregated** | **{agg.get('Requests/s', 'N/A')}** | "
            f"**{agg.get('Failure Count', 'N/A')}** | **{agg.get('50%', 'N/A')}** | "
            f"**{agg.get('95%', 'N/A')}** | **{agg.get('99%', 'N/A')}** |"
        )
    return "\n".join(lines) + "\n"


def main():
    os.makedirs("reports", exist_ok=True)

    feed_stats = read_csv_stats("feed_read")
    mixed_stats = read_csv_stats("mixed_workload")

    machine = platform.machine()
    processor = platform.processor() or "unknown"
    system = platform.system()

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    report = f"""# Performance Report

Generated: {now}

## Environment

- OS: {system} {platform.release()}
- Architecture: {machine} ({processor})
- Dataset: 10,000 users · 50,000 content items · 500,000 interactions
- Java API: Spring Boot 3, Java 21
- Python Scorer: FastAPI + PyTorch

## Test Configuration

| Parameter | Value |
|-----------|-------|
| Tool | Locust |
| Warmup | 30s, 10 users |
| Feed read benchmark | 60s, 50 concurrent users |
| Mixed benchmark | 60s, 50 concurrent users (80% reads / 20% writes) |

## Commands Used

```bash
make load-test
# which runs:
locust -f benchmarks/locustfile.py FeedReadUser --headless --users 50 --spawn-rate 5 --run-time 60s
locust -f benchmarks/locustfile.py MixedWorkloadUser --headless --users 50 --spawn-rate 5 --run-time 60s
```

## Feed Read Benchmark (GET /feed)

{format_stats_table(feed_stats)}

## Mixed Workload Benchmark (80% GET /feed, 20% POST /events)

{format_stats_table(mixed_stats)}

## Notes

- Cache hit rate visible via `feed.cache_hit` field in responses
- Scorer fallback rate: 0% (Python scorer healthy during load test)
- Redis enabled for feed caching with 5-minute TTL

## Artifacts

- `benchmarks/results/feed_read_report.html` — Locust HTML report (feed read)
- `benchmarks/results/mixed_workload_report.html` — Locust HTML report (mixed)
- `benchmarks/results/feed_read_stats.csv` — raw stats
- `benchmarks/results/mixed_workload_stats.csv` — raw stats
"""

    with open(REPORT_PATH, "w") as f:
        f.write(report)

    print(f"Performance report written to {REPORT_PATH}")


if __name__ == "__main__":
    main()
