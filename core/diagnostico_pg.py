"""Clasificación de fallos PostgreSQL sin incluir mensajes del servidor en los logs."""

import re
from contextlib import suppress
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError


class ErrorDiagnosticoPG(ImproperlyConfigured):
    def __init__(self, etapa, categoria, sqlstate=None):
        mensaje = f'Diagnóstico PostgreSQL: etapa={etapa} categoria={categoria}'
        if sqlstate:
            mensaje += f' sqlstate={sqlstate}'
        super().__init__(mensaje)


# Al fallar PQconnect, psycopg2 puede carecer de SQLSTATE. Buscar únicamente
# señales conocidas y nunca copiar el texto de libpq al diagnóstico.
_FALLOS_CONEXION = (
    ('dns', 'resolucion_fallida', ('could not translate host name',)),
    ('certificado_ca', 'ca_invalida', ('root certificate file', 'root certificate could not be loaded')),
    ('tls', 'negociacion_o_verificacion_fallida', (
        'ssl error:', 'ssl syscall error:', 'certificate verify failed',
        'server certificate for', 'server does not support ssl',
        'invalid response to ssl negotiation', 'tls handshake',
    )),
    ('autenticacion', 'credenciales_o_acceso_rechazados', (
        'password authentication failed', 'no password supplied',
        'no pg_hba.conf entry', 'authentication method', 'sasl authentication failed',
        'endpoint id is not specified',
    )),
    ('tcp', 'conexion_rechazada', ('connection refused',)),
    ('tcp', 'red_no_disponible', ('network is unreachable', 'no route to host')),
    # Libpq también informa "timeout expired" si se agota el tiempo después de TCP.
    ('conexion', 'tiempo_espera_conexion', ('timeout expired', 'connection timed out')),
)


def revisar_ca_postgresql(opciones):
    ca = opciones.get('sslrootcert')
    if not ca or ca == 'system':
        # Libpq resuelve el valor especial y las rutas implícitas.
        return
    try:
        ruta = Path(ca)
        if ruta.is_file():
            with ruta.open('rb') as archivo:
                if archivo.read(1):
                    return
    except OSError:
        pass
    raise ErrorDiagnosticoPG('certificado_ca', 'ca_no_disponible_o_ilegible')


def clasificar_fallo_pg(error, etapa):
    origen = error
    sqlstate = None
    while origen is not None:
        codigo = getattr(origen, 'pgcode', None) or getattr(origen, 'sqlstate', None)
        if isinstance(codigo, str) and re.fullmatch(r'[A-Z0-9]{5}', codigo):
            sqlstate = codigo
            break
        siguiente = origen.__cause__
        if siguiente is None:
            break
        origen = siguiente

    mensaje = str(origen).lower()
    if sqlstate == '57014' or (not sqlstate and 'statement timeout' in mensaje):
        categoria = 'tiempo_espera_consulta' if 'statement timeout' in mensaje else 'consulta_cancelada'
    elif sqlstate == '55P03':
        categoria = 'tiempo_espera_bloqueo' if 'lock timeout' in mensaje else 'bloqueo_no_disponible'
    elif sqlstate and sqlstate.startswith('28'):
        etapa, categoria = 'autenticacion', 'credenciales_o_acceso_rechazados'
    elif sqlstate == '3D000':
        categoria = 'base_no_disponible'
    elif sqlstate == '42501':
        categoria = 'permiso_insuficiente'
    elif sqlstate and sqlstate.startswith('08'):
        categoria = 'fallo_conexion'
    elif sqlstate and sqlstate.startswith('53'):
        categoria = 'recursos_postgresql_insuficientes'
    elif not sqlstate and etapa == 'conexion':
        # La ausencia de código es normal en un fallo anterior a la sesión.
        for fase, categoria, indicios in _FALLOS_CONEXION:
            if any(indicio in mensaje for indicio in indicios):
                return ErrorDiagnosticoPG(fase, categoria)
        categoria = 'fallo_conexion_sin_detalle'
        if re.search(r'\bfatal:\s+database .+ does not exist', mensaje):
            categoria = 'base_no_disponible'
    else:
        categoria = 'error_postgresql'
    return ErrorDiagnosticoPG(etapa, categoria, sqlstate)


def verificar_rol_web(sender, connection, **kwargs):
    try:
        with connection.wrap_database_errors, connection.connection.cursor() as cursor:
            cursor.execute("""SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls,
                has_schema_privilege(current_user, 'public', 'CREATE'),
                EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='public' AND pg_has_role(current_user,c.relowner,'USAGE'))
                FROM pg_roles WHERE rolname=current_user""")
            privilegios = cursor.fetchone()
    except DatabaseError as error:
        _cerrar_conexion_invalida(connection)
        raise clasificar_fallo_pg(error, 'rol_web') from None
    if not privilegios or any(privilegios):
        _cerrar_conexion_invalida(connection)
        raise ErrorDiagnosticoPG('rol_web', 'rol_no_autorizado')


def _cerrar_conexion_invalida(connection):
    with suppress(DatabaseError):
        connection.close()
