"""Carga completa exclusivamente en un destino PostgreSQL de capacitación verificado."""

import os

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connection

from core.models import RelojDemo, Usuario
from financiero.calendario import legado_sintetico
from simulacion.generador import _generar_escenario

from .antecedentes import _completar_escenarios
from .destino_pg import validar_configuracion, verificar_identidad_pg
from .escenario import EscenarioInstitucional

PERFIL = 'config.settings_demo_institucional_pg'


def cargar_escenario_pg():
    if (settings.SETTINGS_MODULE != PERFIL or connection.vendor != 'postgresql'
            or not connection.in_atomic_block):
        raise ImproperlyConfigured('La carga requiere una transacción en el perfil PostgreSQL de capacitación.')
    host, digest = validar_configuracion(os.environ)
    verificar_identidad_pg(connection, host, digest)
    with legado_sintetico():
        escenario = _generar_escenario(EscenarioInstitucional())
    _completar_escenarios(escenario)
    RelojDemo.objects.update_or_create(pk=1, defaults={'instante': escenario.reloj})
    Usuario.objects.update(debe_cambiar_password=True)
    return escenario
