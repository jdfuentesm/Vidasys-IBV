#!/bin/sh
set -eu
# No conecta con la base, no migra ni siembra datos.
python manage.py check --deploy --fail-level WARNING
python manage.py collectstatic --noinput
