#!/bin/sh
set -eu
export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings_demo_pg}"
case "$DJANGO_SETTINGS_MODULE" in
  config.settings_production)
    python manage.py check --deploy --fail-level WARNING
    python manage.py auditar_destino_pg --exigir-listo
    ;;
  config.settings_demo_institucional_pg)
    python manage.py check
    python manage.py verificar_demo_institucional
    ;;
  config.settings_demo_pg)
    python manage.py check
    python manage.py verificar_demo_pg
    ;;
  *) echo "Perfil web no autorizado." >&2; exit 1 ;;
esac
python manage.py collectstatic --noinput
exec gunicorn config.wsgi:application --config deploy/gunicorn.conf.py
