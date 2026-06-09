#!/usr/bin/env bash
set -euo pipefail

echo "=== Running load tests ==="

JAVA_API_URL=${JAVA_API_URL:-http://localhost:8080}
RESULTS_DIR="benchmarks/results"
mkdir -p "$RESULTS_DIR"

# Check Java API is up
echo "Checking Java API health..."
curl -sf "$JAVA_API_URL/health" || { echo "Java API not ready"; exit 1; }
echo "Java API is healthy."

# Install locust if not present
if ! command -v locust &> /dev/null; then
  pip install locust --quiet
fi

echo ""
echo "--- Warmup (30s, 10 users) ---"
locust -f benchmarks/locustfile.py FeedReadUser \
  --host "$JAVA_API_URL" \
  --headless \
  --users 10 \
  --spawn-rate 2 \
  --run-time 30s \
  --quiet 2>/dev/null || true

echo ""
echo "--- Feed read benchmark (60s, 50 users) ---"
locust -f benchmarks/locustfile.py FeedReadUser \
  --host "$JAVA_API_URL" \
  --headless \
  --users 50 \
  --spawn-rate 5 \
  --run-time 60s \
  --html "$RESULTS_DIR/feed_read_report.html" \
  --csv "$RESULTS_DIR/feed_read" 2>&1 | tail -20

echo ""
echo "--- Mixed workload benchmark (60s, 50 users, 80/20) ---"
locust -f benchmarks/locustfile.py MixedWorkloadUser \
  --host "$JAVA_API_URL" \
  --headless \
  --users 50 \
  --spawn-rate 5 \
  --run-time 60s \
  --html "$RESULTS_DIR/mixed_workload_report.html" \
  --csv "$RESULTS_DIR/mixed_workload" 2>&1 | tail -20

echo ""
echo "Generating performance report..."
python3 scripts/generate_perf_report.py

echo "=== Load test complete ==="
echo "Reports: $RESULTS_DIR/"
