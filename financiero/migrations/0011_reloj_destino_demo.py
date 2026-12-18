from pathlib import Path

from django.conf import settings
from django.db import migrations


def ajustar(apps, editor):
    conexion = editor.connection
    if conexion.vendor != 'postgresql' or conexion.settings_dict['NAME'] != 'vidasys_demo_2027':
        return
    with conexion.cursor() as cursor:
        cursor.execute("SELECT to_regclass('vidasys_capacitacion.identidad'), to_regclass('public.obligacion')")
        marcador, obligacion = cursor.fetchone()
        if not marcador or not obligacion:
            return  # El instalador vacío carga estas funciones después de las migraciones.
        ruta = Path(settings.BASE_DIR) / 'database/scripts'
        cursor.execute((ruta / '25_solvencia_canonica_f91.sql').read_text())
        recalcular = (ruta / 'demo_recalcular_estado.sql').read_text().split('CREATE FUNCTION demo_actualizar_pago', 1)[0]
        cursor.execute(recalcular.replace('CREATE FUNCTION recalcular_estado_obligacion',
                                          'CREATE OR REPLACE FUNCTION recalcular_estado_obligacion', 1))


class Migration(migrations.Migration):
    dependencies = [('financiero', '0010_alter_anulaciondonacion_fecha_and_more')]
    operations = [migrations.RunPython(ajustar, migrations.RunPython.noop)]
