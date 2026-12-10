#!/bin/sh
# Render start command (no shell on free plan, so setup is here)
set -e
python -m alembic upgrade head

# seeds are safe to rerun, a failed seed must not stop the API
if [ "$SEED_ON_START" = "true" ]; then
  python -m scripts.seed_users && python -m scripts.seed_jobs || echo "WARNING: seeding failed"
  python -m scripts.ingest_knowledge || echo "WARNING: policy ingest failed"
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}"
