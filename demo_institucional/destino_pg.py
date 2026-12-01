"""Protecciones de la base PostgreSQL exclusiva de capacitación."""

import hashlib
import hmac
import re
from contextlib import suppress

from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError

from core.diagnostico_pg import verificar_rol_web

BASE = 'vidasys_demo_2027'
ROL = 'vidasys_demo_2027_web'


def validar_configuracion(entorno):
    host = entorno.get('F10_DB_HOST_AUTORIZADO', '')
    token = entorno.get('F10_IDENTIDAD_DESTINO', '')
    if (
        not re.fullmatch(r'[a-zA-Z0-9.-]+', host)
        or host.lower() != entorno.get('DB_HOST', '').lower()
        or entorno.get('DB_NAME') != BASE
        or entorno.get('DB_USER') != ROL
        or not re.fullmatch(r'[A-Za-z0-9_-]{43,}', token)
        or any(entorno.get(variable) for variable in ('PGHOSTADDR', 'PGSERVICE', 'PGOPTIONS'))
    ):
        raise ImproperlyConfigured('La identidad del entorno PostgreSQL de capacitación es inválida.')
    return host.lower(), hashlib.sha256(token.encode('ascii')).hexdigest()


def verificar_identidad_pg(conexion, host_esperado, digest_esperado):
    cliente = conexion.connection
    try:
        opciones = cliente.get_dsn_parameters()
        if (
            conexion.vendor != 'postgresql' or conexion.alias != 'default'
            or opciones.get('host', '').lower() != host_esperado
            or opciones.get('hostaddr') or opciones.get('sslmode') != 'verify-full'
            or not cliente.info.ssl_in_use
            or opciones.get('dbname') != BASE or opciones.get('user') != ROL
        ):
            raise ImproperlyConfigured('La conexión no corresponde a la identidad TLS de capacitación.')
        verificar_rol_web(None, conexion)
        with conexion.wrap_database_errors, cliente.cursor() as cursor:
            cursor.execute("""SELECT current_database(), current_user, session_user,
                current_setting('server_version_num')::int,
                EXISTS (SELECT 1 FROM pg_database WHERE datname = 'gestion_ibv'),
                has_schema_privilege(current_user, 'vidasys_capacitacion', 'CREATE'),
                has_table_privilege(current_user, 'vidasys_capacitacion.identidad', 'INSERT,UPDATE,DELETE,TRUNCATE'),
                marcador.sha256
                FROM vidasys_capacitacion.identidad AS marcador""")
            filas = cursor.fetchall()
        if len(filas) != 1:
            raise ImproperlyConfigured('Falta el marcador único de capacitación.')
        base, rol, sesion, version, institucional, puede_crear, puede_escribir, digest = filas[0]
        if (
            (base, rol, sesion) != (BASE, ROL, ROL) or not 170000 <= version < 180000
            or institucional or puede_crear or puede_escribir
            or not isinstance(digest, str) or not hmac.compare_digest(digest, digest_esperado)
        ):
            raise ImproperlyConfigured('La identidad física de capacitación no coincide.')
    except (DatabaseError, ImproperlyConfigured):
        with suppress(DatabaseError):
            conexion.close()
        raise ImproperlyConfigured('Destino PostgreSQL de capacitación rechazado.') from None
