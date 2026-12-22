"""Inspección de catálogo y contadores sintéticos: nunca cambia el destino."""
import hashlib
import json
import re
from pathlib import Path
from time import monotonic
from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction, DatabaseError
from django.db.migrations.loader import MigrationLoader

from core.diagnostico_pg import ErrorDiagnosticoPG, clasificar_fallo_pg, revisar_ca_postgresql


def inspeccionar():
    if connection.vendor != 'postgresql':
        raise CommandError('La inspección requiere PostgreSQL; no acepta SQLite.')
    bloqueos = []
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('SET TRANSACTION READ ONLY')
            cursor.execute("SET LOCAL statement_timeout = '15s'")
            cursor.execute('SHOW server_version_num')
            version = int(cursor.fetchone()[0])
            if not 170000 <= version < 180000:
                bloqueos.append('Versión distinta de PostgreSQL 17 validado: requiere ensayo específico.')
            cursor.execute("""SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,
                has_schema_privilege(current_user,'public','CREATE') FROM pg_roles WHERE rolname=current_user""")
            privilegios = cursor.fetchone()
            if any(privilegios):
                bloqueos.append('El rol de ejecución tiene privilegios administrativos o CREATE.')
            cliente = connection.connection
            info = cliente.info
            tls_cliente = info.ssl_in_use
            sslmode = cliente.get_dsn_parameters().get('sslmode')
            protocolo = info.ssl_attribute('protocol') if tls_cliente else None
            cifrado = info.ssl_attribute('cipher') if tls_cliente else None
            if getattr(settings, 'SETTINGS_MODULE', '') == 'config.settings_production':
                if not tls_cliente:
                    bloqueos.append('La conexión productiva del cliente no tiene TLS activo.')
                if sslmode != 'verify-full':
                    bloqueos.append('La conexión productiva del cliente requiere sslmode=verify-full.')
            # Un proxy puede terminar el TLS del cliente antes de llegar al backend.
            cursor.execute("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
            fila_tls_backend = cursor.fetchone()
            tls_backend = fila_tls_backend[0] if fila_tls_backend else None
            tablas = set(connection.introspection.table_names(cursor))
            for modelo in apps.get_models(include_auto_created=True):
                if modelo._meta.proxy:
                    continue
                tabla = modelo._meta.db_table
                if tabla not in tablas:
                    bloqueos.append('Falta tabla: ' + tabla)
                    continue
                columnas = {d.name: d for d in connection.introspection.get_table_description(cursor, tabla)}
                restricciones = connection.introspection.get_constraints(cursor, tabla)
                for campo in modelo._meta.local_fields:
                    if campo.column not in columnas:
                        bloqueos.append('Falta columna: ' + tabla + '.' + campo.column)
                        continue
                    if columnas[campo.column].null_ok != campo.null:
                        bloqueos.append('Nulabilidad incompatible: ' + tabla + '.' + campo.column)
                    if campo.unique and not any((r['unique'] or r['primary_key']) and r['columns'] == [campo.column]
                                                for r in restricciones.values()):
                        bloqueos.append('Falta unicidad: ' + tabla + '.' + campo.column)
                    if campo.remote_field and getattr(campo, 'db_constraint', True):
                        destino = (campo.remote_field.model._meta.db_table, campo.target_field.column)
                        if not any(r['columns'] == [campo.column] and r['foreign_key'] == destino for r in restricciones.values()):
                            bloqueos.append('Falta FK: ' + tabla + '.' + campo.column)
                for campos in modelo._meta.unique_together:
                    nombres = [modelo._meta.get_field(n).column for n in campos]
                    if not any((r['unique'] or r['primary_key']) and r['columns'] == nombres for r in restricciones.values()):
                        bloqueos.append('Falta unicidad compuesta: ' + tabla + '.' + ','.join(nombres))
                for restriccion in modelo._meta.constraints:
                    if restriccion.name not in restricciones:
                        bloqueos.append('Falta restricción: ' + restriccion.name)
            hashes = {}
            for firma in ('estudiante_esta_solvente(bigint,date)', 'recalcular_estado_obligacion(bigint)'):
                cursor.execute('SELECT prosrc FROM pg_proc WHERE oid=to_regprocedure(%s)', [firma])
                fila = cursor.fetchone()
                if not fila:
                    bloqueos.append('Falta función: ' + firma)
                else:
                    hashes[firma] = hashlib.sha256(fila[0].encode()).hexdigest()
                    if firma.startswith('estudiante_esta_solvente'):
                        sql = (Path(settings.BASE_DIR) / 'database/scripts/27_solvencia_saldos_iniciales.sql').read_text()
                        if fila[0].strip() != sql.split('$$')[1].strip():
                            bloqueos.append('La función de solvencia no coincide con SQL 27.')
            for vista in ('vw_estado_cuenta_estudiante', 'vw_resumen_cuenta_estudiante', 'vw_acceso_portal_estudiante'):
                cursor.execute("SELECT pg_get_viewdef(oid,true) FROM pg_class WHERE oid=to_regclass(%s) AND relkind='v'", [vista])
                fila = cursor.fetchone()
                if not fila:
                    bloqueos.append('Falta vista: ' + vista)
                else:
                    hashes[vista] = hashlib.sha256(fila[0].encode()).hexdigest()
                    if vista == 'vw_resumen_cuenta_estudiante' and not re.search(r"estado_obligacion[\s():a-zA-Z_]*<>\s*'ANULADA'", fila[0]):
                        bloqueos.append('La vista resumen no excluye ANULADA conforme a SQL 26.')
            cursor.execute("SELECT attgenerated FROM pg_attribute WHERE attrelid=to_regclass('obligacion') AND attname='monto_final'")
            if cursor.fetchone() != ('s',):
                bloqueos.append('Falta monto_final generado STORED.')
            if 'usuario' in tablas:
                cursor.execute("SELECT COUNT(*) FROM usuario WHERE numero_usuario LIKE 'sim-%%' OR numero_usuario LIKE 'demo-%%'")
                simulados = cursor.fetchone()[0]
                if simulados:
                    bloqueos.append('Existen cuentas identificadas como simulación/demo; no publicar como producción.')
            else:
                simulados = None
            loader = MigrationLoader(connection)
            pendientes = sorted(set(loader.disk_migrations) - set(loader.applied_migrations))
            if pendientes:
                bloqueos.append('Historial de migraciones incompleto; reconciliar sin --fake automático.')
    return {'solo_lectura': True, 'version_num': version, 'tls': bool(tls_backend),
            'tls_cliente': {'activo': tls_cliente, 'sslmode': sslmode,
                            'protocolo': protocolo, 'cifrado': cifrado},
            'tls_backend': tls_backend,
            'cuentas_simuladas': simulados, 'migraciones_pendientes': pendientes,
            'huellas_funciones_vistas': hashes, 'bloqueantes': bloqueos,
            'limite': 'No certifica definiciones completas de CHECK/índices/triggers ni identidades sintéticas no reconocibles. Revisar pg_dump --schema-only antes de autorizar DDL.'}


class Command(BaseCommand):
    help = 'Comprobar el destino mediante transacción READ ONLY; no imprime credenciales ni registros.'

    def add_arguments(self, parser):
        parser.add_argument('--exigir-listo', action='store_true')

    def handle(self, *args, **options):
        if connection.vendor != 'postgresql':
            raise CommandError('La inspección requiere PostgreSQL; no acepta SQLite.')

        etapa = 'conexion'
        inicio = monotonic()
        exigir_listo = options['exigir_listo']
        try:
            if getattr(settings, 'SETTINGS_MODULE', '') == 'config.settings_production':
                revisar_ca_postgresql(connection.settings_dict.get('OPTIONS', {}))
            if exigir_listo:
                self.stderr.write('Diagnóstico PostgreSQL: etapa=conexion estado=inicio')
            connection.ensure_connection()
            etapa = 'consultas_auditoria'
            if exigir_listo:
                segundos = monotonic() - inicio
                self.stderr.write(
                    f'Diagnóstico PostgreSQL: etapa=conexion estado=ok segundos={segundos:.2f}'
                )
                self.stderr.write('Diagnóstico PostgreSQL: etapa=consultas_auditoria estado=inicio')
            inicio = monotonic()
            informe = inspeccionar()
        except ErrorDiagnosticoPG as error:
            raise CommandError(f'No se pudo comprobar el destino. {error}') from None
        except DatabaseError as error:
            if etapa == 'conexion' and connection.connection is not None:
                # Django ya obtuvo una sesión, pero falló al inicializarla.
                etapa = 'inicio_sesion'
            diagnostico = clasificar_fallo_pg(error, etapa)
            raise CommandError(f'No se pudo comprobar el destino. {diagnostico}') from None
        except Exception:
            # El límite del comando de arranque no publica excepciones imprevistas.
            raise CommandError(
                'No se pudo comprobar el destino. Diagnóstico PostgreSQL: '
                f'etapa={etapa} categoria=error_interno'
            ) from None

        self.stdout.write(json.dumps(informe, ensure_ascii=False, indent=2))
        if exigir_listo:
            if informe['bloqueantes']:
                raise CommandError(
                    'El destino no está preparado. Diagnóstico PostgreSQL: '
                    'etapa=consultas_auditoria categoria=bloqueantes_detectados'
                )
            segundos = monotonic() - inicio
            self.stderr.write(
                f'Diagnóstico PostgreSQL: etapa=consultas_auditoria estado=ok segundos={segundos:.2f}'
            )
