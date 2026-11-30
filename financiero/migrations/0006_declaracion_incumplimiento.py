"""Amplía únicamente el historial administrado revision_convenio; no tablas históricas."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies=[('financiero','0005_donaciones_padrinazgos')]
    operations=[
        migrations.RemoveConstraint(model_name='revisionconvenio',name='rev_conv_destino_coherente'),
        migrations.AlterField(model_name='revisionconvenio',name='accion',field=models.CharField(max_length=15,choices=[
            ('MODIFICACION','Modificación'),('CANCELACION','Cancelación'),('INCUMPLIMIENTO','Declaración de incumplimiento')])),
        migrations.AddConstraint(model_name='revisionconvenio',constraint=models.CheckConstraint(condition=(
            models.Q(accion__in=['CANCELACION','INCUMPLIMIENTO'],nuevo__isnull=True)|
            models.Q(accion='MODIFICACION',nuevo__isnull=False)),name='rev_conv_destino_coherente')),
    ]
