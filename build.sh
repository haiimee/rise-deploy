#!/usr/bin/env bash
# Build step for Render / Railway / Heroku-style hosts.
# Installs dependencies and collects static files. Database setup happens in
# start.sh so a fresh ephemeral container is always initialised.
set -o errexit
set -o pipefail

python -m pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --noinput
