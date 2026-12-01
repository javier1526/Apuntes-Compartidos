#!/usr/bin/env bash
set -euo pipefail

: "${DATABASE_URL:?Configura DATABASE_URL en el servicio de Render.}"
export DJANGO_DEBUG=False

python -m pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput

if [[ "${CREAR_CUENTAS_DEMO:-}" == "true" ]]; then
    python manage.py crear_cuentas_demo
fi
