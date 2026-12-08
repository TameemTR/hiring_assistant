#!/bin/sh
# Start command on Render. Free services have no shell, so setup happens here.
set -e
python -m alembic upgrade head

# Every seed step is safe to run again. A seed problem must not stop the API.
if [ "$SEED_ON_START" = "true" ]; then
  python -m scripts.seed_users && python -m scripts.seed_jobs || echo "WARNING: seeding failed"
  python -m scripts.ingest_knowledge || echo "WARNING: policy ingest failed"
fi

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}"
