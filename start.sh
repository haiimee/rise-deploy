#!/usr/bin/env bash
# Web process for Render / Railway / Heroku-style hosts.
# Migrates, optionally bootstraps the demo dataset, then starts Gunicorn.
set -o errexit
set -o pipefail

python manage.py migrate --noinput

if [ "${RISE_DEMO_MODE:-0}" = "1" ]; then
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
