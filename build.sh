#!/usr/bin/env bash

set -o errexit

# Install project dependencies
pip install -r requirements.txt

# Collect static files
python manage.py collectstatic --noinput

# Apply database migrations
python manage.py migrate

# Initialize production database
python manage.py createsuperuser --noinput

python manage.py shell -c "from aggregator.views import setup_office_metrics; setup_office_metrics()"