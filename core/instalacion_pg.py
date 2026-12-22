"""Esquema inicial declarado: solo PostgreSQL VACÍO, nunca actualización histórica."""
from pathlib import Path
from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, transaction


def instalar_vacio():
    if connection.vendor != 'postgresql':
        raise CommandError('La instalación exige PostgreSQL 17 vacío.')
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(824617205)')
            cursor.execute('SHOW server_version_num')
            if not 170000 <= int(cursor.fetchone()[0]) < 180000:
                raise CommandError('Versión distinta del PostgreSQL 17 validado.')
            cursor.execute("""SELECT EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema')
                OR EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema')
                OR EXISTS(SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace
                WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema')""")
            if cursor.fetchone()[0]:
                raise CommandError('La base contiene objetos. No se modifica, completa ni reinicializa.')
        # Las tablas históricas managed=False se crean SOLO en esta base nueva.
        # Diferir FK evita depender de tablas administradas aún no migradas.
        with connection.schema_editor() as editor:
            for label in ('core', 'academico', 'financiero'):
                for modelo in apps.get_app_config(label).get_models():
                    if not modelo._meta.managed:
                        editor.create_model(modelo)
            diferidas = list(editor.deferred_sql)
            editor.deferred_sql.clear()
        with connection.cursor() as cursor:
            cursor.execute('ALTER TABLE obligacion ADD COLUMN monto_final NUMERIC(10,2) GENERATED ALWAYS AS (monto_original-monto_descuento) STORED')
        call_command('migrate', interactive=False, verbosity=0)
        with connection.cursor() as cursor:
            for sql in diferidas:
                cursor.execute(str(sql))
            for nombre in ('demo_restricciones.sql', '15_funcion_solvencia_estudiante.sql',
                '27_solvencia_saldos_iniciales.sql', '16_vw_acceso_portal_estudiante.sql',
                '28_estado_cuenta_saldos_iniciales.sql', '14_vw_resumen_cuenta_estudiante.sql',
                '26_resumen_saldo_anuladas_f93.sql', 'demo_recalcular_estado.sql'):
                cursor.execute((Path(settings.BASE_DIR) / 'database/scripts' / nombre).read_text())
