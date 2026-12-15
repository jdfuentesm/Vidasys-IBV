from django.db import migrations


def hacer_opcional_ciclo(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('ALTER TABLE materia ALTER COLUMN numero_ciclo_formativo DROP NOT NULL')


class Migration(migrations.Migration):
    dependencies = [('academico', '0004_correlativoestudiante_fotoestudiante_and_more')]
    operations = [migrations.RunPython(hacer_opcional_ciclo)]
