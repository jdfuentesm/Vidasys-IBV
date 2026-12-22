"""Amplía el esquema histórico sin reconstruir ni mover sus obligaciones."""

from pathlib import Path

from django.conf import settings
from django.db import migrations


def aplicar(apps, editor):
    if editor.connection.vendor != 'postgresql':
        return
    with editor.connection.cursor() as cursor:
        cursor.execute("""
            ALTER TABLE public.obligacion
                ADD COLUMN IF NOT EXISTS id_estudiante_origen bigint
                    REFERENCES public.estudiante(id_estudiante),
                ALTER COLUMN id_matricula DROP NOT NULL,
                ALTER COLUMN fecha_vencimiento DROP NOT NULL
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS obligacion_estudiante_origen_idx
                ON public.obligacion (id_estudiante_origen) WHERE id_estudiante_origen IS NOT NULL
        """)
        cursor.execute("""
            SELECT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conrelid = 'public.obligacion'::regclass
                    AND conname = 'obligacion_origen_exclusivo'
            )
        """)
        if not cursor.fetchone()[0]:
            cursor.execute("""
                ALTER TABLE public.obligacion ADD CONSTRAINT obligacion_origen_exclusivo CHECK (
                    (id_estudiante_origen IS NULL AND id_matricula IS NOT NULL AND fecha_vencimiento IS NOT NULL)
                    OR (id_estudiante_origen IS NOT NULL AND id_matricula IS NULL)
                )
            """)
        cursor.execute("SELECT to_regprocedure('estudiante_esta_solvente(bigint,date)') IS NOT NULL")
        if cursor.fetchone()[0]:
            ruta = Path(settings.BASE_DIR) / 'database/scripts'
            for nombre in ('27_solvencia_saldos_iniciales.sql', '28_estado_cuenta_saldos_iniciales.sql'):
                cursor.execute((ruta / nombre).read_text())


class Migration(migrations.Migration):
    dependencies = [('financiero', '0012_saldoinicial')]
    operations = [migrations.RunPython(aplicar)]
