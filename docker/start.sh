#!/bin/sh
# Container entrypoint: apply migrations, then serve. Render injects $PORT.
set -e
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  alembic upgrade head
fi
# Optional first-run bootstrap: create/promote the Super Admin from dashboard env vars.
# Idempotent; never resets an existing password. Remove SUPERADMIN_PASSWORD afterwards.
if [ -n "${SUPERADMIN_EMAIL:-}" ] && [ -n "${SUPERADMIN_PASSWORD:-}" ]; then
  python -m scripts.create_admin || echo "Super admin bootstrap failed; see the error above."
fi
# Fictional sample documents for the public demo + re-index after an embedding-model change. Never fatal.
python -m scripts.seed_demo || true
exec uvicorn backend.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}" \
  --no-server-header
