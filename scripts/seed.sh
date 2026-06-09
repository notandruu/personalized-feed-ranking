#!/usr/bin/env bash
set -euo pipefail

echo "=== Seeding database ==="

# Load env if .env exists
if [ -f .env ]; then
  export $(grep -v '^#' .env | xargs)
fi

POSTGRES_HOST=${POSTGRES_HOST:-localhost}
POSTGRES_PORT=${POSTGRES_PORT:-5432}
POSTGRES_DB=${POSTGRES_DB:-feedranker}
POSTGRES_USER=${POSTGRES_USER:-feedranker}
POSTGRES_PASSWORD=${POSTGRES_PASSWORD:-feedranker}

echo "Waiting for PostgreSQL to be ready..."
until PGPASSWORD=$POSTGRES_PASSWORD psql -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\q' 2>/dev/null; do
  echo "  PostgreSQL not ready, retrying in 2s..."
  sleep 2
done
echo "PostgreSQL is ready."

echo "Running Python seed generator..."
docker compose exec -e POSTGRES_HOST=postgres python-ranker \
  python training/generate_synthetic_data.py \
  --users 10000 \
  --content 50000 \
  --interactions 500000 \
  --seed 42

echo "=== Seed complete ==="
