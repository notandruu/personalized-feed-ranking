#!/usr/bin/env bash
set -euo pipefail

echo "=== Training ranking model ==="

docker compose exec python-ranker \
  curl -s -X POST http://localhost:8000/train | python3 -m json.tool

echo "=== Training complete ==="
