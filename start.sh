#!/usr/bin/env bash
# Web process for Render / Railway / Heroku-style hosts.
# Restores the pre-seeded SQLite demo database when needed, migrates, then
# starts Gunicorn. Database setup happens before the port binds, so the free
# demo does not spend minutes seeding 600 students on every cold start.
set -o errexit
set -o pipefail

restored_seed=0
if [ -z "${RISE_DATABASE_URL:-}" ] && [ ! -f db.sqlite3 ] && [ -f demo/seed.sqlite3 ]; then
  echo "Restoring pre-seeded demo database..."
  cp demo/seed.sqlite3 db.sqlite3
  restored_seed=1
fi

python manage.py migrate --noinput

# The restored seed database already contains students, predictions and demo
# accounts, so only bootstrap when starting from an empty/persistent database.
if [ "${RISE_DEMO_MODE:-0}" = "1" ] && [ "$restored_seed" = "0" ]; then
  python manage.py bootstrap_demo
fi

# One worker keeps RAM low on free tiers (scikit-learn is memory-hungry).
# Raise WEB_CONCURRENCY on a larger plan.
exec gunicorn rise.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-1}" \
  --threads "${WEB_THREADS:-4}" \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
