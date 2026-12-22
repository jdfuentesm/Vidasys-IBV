"""Identidad del semestre institucional a partir del inicio de la oferta."""

from datetime import date


def clave(fecha):
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha)
    return f'{fecha.year:04d}-{1 if fecha.month <= 6 else 2:02d}'


def expresion_sql(vendor, campo):
    if vendor == 'postgresql':
        return f"TO_CHAR({campo}, 'YYYY') || CASE WHEN EXTRACT(MONTH FROM {campo}) <= 6 THEN '-01' ELSE '-02' END"
    return f"SUBSTR({campo}, 1, 4) || CASE WHEN SUBSTR({campo}, 6, 2) <= '06' THEN '-01' ELSE '-02' END"


def diagnostico_duplicadas(cursor, vendor):
    periodo = expresion_sql(vendor, 'c.fecha_inicio')
    cursor.execute(f"""
        SELECT m.id_estudiante, {periodo} AS semestre, m.id_matricula, m.id_ciclo,
               c.numero_ciclo, m.estado
        FROM matricula m JOIN ciclo_academico c ON c.id_ciclo = m.id_ciclo
        ORDER BY m.id_estudiante, semestre, m.id_matricula
    """)
    grupos = {}
    for estudiante, semestre, pk, ciclo, formativo, estado in cursor.fetchall():
        grupos.setdefault((estudiante, semestre), []).append({
            'matricula': pk, 'ciclo': ciclo, 'formativo': formativo, 'estado': estado,
        })
    return [{'estudiante': e, 'semestre': s, 'matriculas': filas,
             'bloquea_actualizacion': sum(f['estado'] == 'ACTIVA' for f in filas) > 1}
            for (e, s), filas in grupos.items() if len(filas) > 1]


def proteger_sqlite(conexion):
    periodo = expresion_sql('sqlite', 'c.fecha_inicio')
    anterior = expresion_sql('sqlite', 'OLD.fecha_inicio')
    nuevo = expresion_sql('sqlite', 'NEW.fecha_inicio')
    with conexion.cursor() as cursor:
        for evento, sufijo in (('INSERT', 'alta'), ('UPDATE OF id_ciclo, semestre_institucional', 'cambio')):
            cursor.execute(f"""
                CREATE TRIGGER IF NOT EXISTS matricula_semestre_{sufijo} BEFORE {evento} ON matricula
                WHEN NEW.semestre_institucional IS NOT (
                    SELECT {periodo} FROM ciclo_academico c WHERE c.id_ciclo=NEW.id_ciclo
                )
                BEGIN SELECT RAISE(ABORT, 'Semestre de matrícula incompatible'); END
            """)
        cursor.execute(f"""
            CREATE TRIGGER IF NOT EXISTS ciclo_semestre_con_matriculas BEFORE UPDATE OF fecha_inicio ON ciclo_academico
            WHEN ({anterior}) <> ({nuevo}) AND EXISTS (SELECT 1 FROM matricula m WHERE m.id_ciclo=OLD.id_ciclo)
            BEGIN SELECT RAISE(ABORT, 'No se puede cambiar el semestre de un ciclo con matrículas'); END
        """)
