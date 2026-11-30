"""Solo DDL manual autorizado: mismas validaciones HTTPS/TLS, credencial DDL separada.

No se usa en Gunicorn. No inicializa, falsea ni aplica migraciones por sí mismo.
"""
from .settings_production import *  # noqa: F403
