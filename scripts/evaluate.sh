#!/usr/bin/env bash
set -euo pipefail

echo "=== Running offline evaluation ==="

docker compose exec -e POSTGRES_HOST=postgres python-ranker \
  python training/evaluate_rankers.py

echo "=== Evaluation complete. Reports written to reports/ ==="

if [ -f reports/eval_report.md ]; then
  echo ""
  cat reports/eval_report.md
fi
