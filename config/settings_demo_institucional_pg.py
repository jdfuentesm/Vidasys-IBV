"""Perfil web de capacitación 2027 con identidad de destino verificada."""

import os
import sys

from django.core.exceptions import ImproperlyConfigured
from django.db.backends.signals import connection_created

from demo_institucional.destino_pg import validar_configuracion, verificar_identidad_pg

_host, _digest = validar_configuracion(os.environ)
if any(not os.environ.get(k) for k in ('DB_PASSWORD', 'DB_PORT', 'SECRET_KEY')):
    raise ImproperlyConfigured('El servicio de capacitación requiere credenciales exclusivas explícitas.')
if any(arg in ('migrate', 'flush', 'test', 'sembrar_demo_pg', 'preparar_demo_pg')
       for arg in sys.argv[1:]):
    raise ImproperlyConfigured('El perfil web de capacitación no permite operaciones de esquema o reinicio.')

from .settings_deploy import *

if DATABASES['default']['OPTIONS']['sslmode'] != 'verify-full':
    raise ImproperlyConfigured('La capacitación requiere TLS verify-full.')
if FINANCIERO_CALENDARIO_BACKEND != 'postgresql':
    raise ImproperlyConfigured('La capacitación PostgreSQL requiere calendario persistente en PostgreSQL.')

SESSION_COOKIE_NAME = 'vidasys_demo_2027_session'
CSRF_COOKIE_NAME = 'vidasys_demo_2027_csrf'
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
ROOT_URLCONF = 'demo_institucional.urls'
LOGIN_RATE_DIRECTORY = '/tmp/vidasys-f10-login-rate'
LOGIN_RATE_WINDOW = 300
LOGIN_RATE_IP_LIMIT = 120
LOGIN_RATE_ACCOUNT_LIMIT = 10
MIDDLEWARE.insert(MIDDLEWARE.index('django.middleware.csrf.CsrfViewMiddleware') + 1,
                  'core.seguridad.LimiteLoginMiddleware')
MIDDLEWARE += ['core.seguridad.RespuestaPrivadaMiddleware',
               'demo_institucional.presentacion.IdentificarExportacionDemo']
TEMPLATES[0]['OPTIONS']['context_processors'].append('demo_institucional.presentacion.contexto_demo')
LOGGING['handlers']['console']['filters'] = ['sin_datos']
LOGGING['filters'] = {'sin_datos': {'()': 'core.seguridad.RegistroSeguro'}}


def _verificar_destino(sender, connection, **kwargs):
    verificar_identidad_pg(connection, _host, _digest)


connection_created.connect(_verificar_destino, weak=False, dispatch_uid='vidasys-capacitacion-destino')

X_FRAME_OPTIONS = 'DENY'
SILENCED_SYSTEM_CHECKS = ['security.W005', 'security.W021', 'mail.E001']

RELOJ_DEMO = True
MIDDLEWARE += ['demo_institucional.reloj.RelojInstitucional']
