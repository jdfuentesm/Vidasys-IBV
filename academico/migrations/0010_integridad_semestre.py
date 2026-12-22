"""Protección del semestre sin fusionar ni corregir matrículas históricas."""

from django.db import migrations


def aplicar(apps, editor):
    from academico.semestres import diagnostico_duplicadas, expresion_sql, proteger_sqlite

    conexion = editor.connection
    if 'matricula' not in conexion.introspection.table_names():
        return  # La simulación SQLite crea las tablas no gestionadas después de migrate.
    pg = conexion.vendor == 'postgresql'
    with conexion.cursor() as cursor:
        if pg:
            cursor.execute('LOCK TABLE ciclo_academico, matricula IN SHARE ROW EXCLUSIVE MODE')
        bloqueos = [g for g in diagnostico_duplicadas(cursor, conexion.vendor) if g['bloquea_actualizacion']]
        if bloqueos:
            ids = ', '.join(f"{g['semestre']}: " + '/'.join(str(f['matricula']) for f in g['matriculas'])
                            for g in bloqueos[:20])
            raise RuntimeError(f'Actualización detenida: {len(bloqueos)} grupos con matrículas activas duplicadas ({ids}). '
                               'Ejecute diagnosticar_matriculas para el informe completo.')
        columnas = {f.name for f in conexion.introspection.get_table_description(cursor, 'matricula')}
        actualiza_tabla_historica = 'semestre_institucional' not in columnas
        if actualiza_tabla_historica:
            cursor.execute('ALTER TABLE matricula ADD COLUMN semestre_institucional varchar(7)')
        periodo = expresion_sql(conexion.vendor, 'c.fecha_inicio')
        cursor.execute(f'''UPDATE matricula SET semestre_institucional =
            (SELECT {periodo} FROM ciclo_academico c WHERE c.id_ciclo=matricula.id_ciclo)
            WHERE semestre_institucional IS NULL OR semestre_institucional = '' ''')
        if actualiza_tabla_historica:
            cursor.execute("""CREATE UNIQUE INDEX uq_matricula_ordinaria_semestre
                ON matricula (id_estudiante, semestre_institucional) WHERE estado = 'ACTIVA'""")
        if pg:
            cursor.execute('ALTER TABLE matricula ALTER COLUMN semestre_institucional SET NOT NULL')
            cursor.execute(f"""
                CREATE OR REPLACE FUNCTION comprobar_semestre_matricula() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    SELECT {periodo} INTO NEW.semestre_institucional
                    FROM ciclo_academico c WHERE c.id_ciclo=NEW.id_ciclo FOR SHARE;
                    RETURN NEW;
                END $$;
                CREATE TRIGGER matricula_semestre_activacion BEFORE INSERT OR UPDATE OF id_ciclo, semestre_institucional
                    ON matricula FOR EACH ROW EXECUTE FUNCTION comprobar_semestre_matricula();
            """)
            anterior = expresion_sql('postgresql', 'OLD.fecha_inicio')
            nuevo = expresion_sql('postgresql', 'NEW.fecha_inicio')
            cursor.execute(f"""
                CREATE OR REPLACE FUNCTION proteger_semestre_ciclo() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    IF ({anterior}) <> ({nuevo})
                       AND EXISTS (SELECT 1 FROM matricula WHERE id_ciclo=OLD.id_ciclo) THEN
                        RAISE EXCEPTION 'No se puede cambiar el semestre de un ciclo con matrículas' USING ERRCODE='23514';
                    END IF;
                    RETURN NEW;
                END $$;
                CREATE TRIGGER ciclo_semestre_con_matriculas BEFORE UPDATE OF fecha_inicio
                    ON ciclo_academico FOR EACH ROW EXECUTE FUNCTION proteger_semestre_ciclo();
            """)
    if not pg:
        proteger_sqlite(conexion)


class Migration(migrations.Migration):
    dependencies = [('academico', '0009_loteantecedentes')]
    operations = [migrations.RunPython(aplicar)]
