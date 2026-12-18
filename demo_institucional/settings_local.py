"""Capacitación local, efímera y desligada del entorno institucional."""

from simulacion.settings import *

DEBUG = False
FINANCIERO_CALENDARIO_BACKEND = 'sqlite'
SESSION_COOKIE_NAME = 'vidasys_demo_2027_session'
CSRF_COOKIE_NAME = 'vidasys_demo_2027_csrf'
MIDDLEWARE = [*MIDDLEWARE, 'demo_institucional.presentacion.IdentificarExportacionDemo']
TEMPLATES[0]['OPTIONS']['context_processors'].append('demo_institucional.presentacion.contexto_demo')
ROOT_URLCONF = 'demo_institucional.urls'

RELOJ_DEMO = True
MIDDLEWARE += ['demo_institucional.reloj.RelojInstitucional']
