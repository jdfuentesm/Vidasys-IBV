"""Informe de solo lectura para revisión de duplicidades."""

import json

from django.core.management.base import BaseCommand
from django.db import connection

from academico.models import Asistencia, Calificacion, InscripcionCurso
from academico.semestres import diagnostico_duplicadas
from financiero.consultas import importes
from financiero.models import DetallePago, Obligacion


class Command(BaseCommand):
    help = 'Lista matrículas e inscripciones duplicadas y los registros financieros y académicos relacionados.'

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            grupos = diagnostico_duplicadas(cursor, connection.vendor)
            cursor.execute("""SELECT id_matricula, id_curso FROM inscripcion_curso
                              GROUP BY id_matricula, id_curso HAVING COUNT(*) > 1
                              ORDER BY id_matricula, id_curso""")
            duplicadas = [{'matricula': m, 'curso': c} for m, c in cursor.fetchall()]
        ids = sorted({f['matricula'] for g in grupos for f in g['matriculas']}
                     | {f['matricula'] for f in duplicadas})
        efectos = {}
        for pk in ids:
            inscripciones = InscripcionCurso.objects.filter(matricula_id=pk)
            cargos = []
            for obligacion in Obligacion.objects.filter(matricula_id=pk).order_by('pk'):
                pagado, donado, saldo = importes(obligacion)
                pagos = list(DetallePago.objects.filter(obligacion=obligacion).values(
                    'pago_id', 'pago__numero_recibo', 'pago__estado', 'monto_aplicado'))
                cargos.append({'id': obligacion.pk, 'estado': obligacion.estado,
                               'descripcion': obligacion.descripcion, 'importe_bruto': obligacion.monto_original,
                               'importe_neto': obligacion.monto_final, 'pago_vigente': pagado,
                               'donaciones': donado, 'saldo': saldo, 'pagos_y_recibos': pagos})
            efectos[pk] = {
                'inscripciones': list(inscripciones.values('pk', 'curso_id', 'estado')),
                'calificaciones': list(Calificacion.objects.filter(inscripcion__in=inscripciones).values_list('pk', flat=True)),
                'asistencias': list(Asistencia.objects.filter(inscripcion__in=inscripciones).values_list('pk', flat=True)),
                'obligaciones': cargos,
                'saldo_asociado_no_anulado': sum(o['saldo'] for o in cargos if o['estado'] != 'ANULADA'),
            }
        self.stdout.write(json.dumps({'grupos': grupos, 'inscripciones_duplicadas': duplicadas,
                                     'efectos': efectos}, ensure_ascii=False, indent=2, default=str))
