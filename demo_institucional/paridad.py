"""Resultados de negocio comparables entre motores a la fecha de capacitación."""

import hashlib
import json
from collections import Counter

from django.db.models import Count, Sum

from academico.models import Asistencia, Calificacion, Curso, InscripcionCurso, Matricula, SesionClase, SolicitudAcademica
from financiero.consultas import importes, solvente
from financiero.models import (Beca, Caja, ConvenioPago, Donacion, Egreso, Ingreso, MovimientoCaja,
                               Obligacion, Pago, RevisionConvenio, SolicitudPadrinazgo)
from reportes.consultas import generar as generar_academico
from reportes.financiero_consultas import generar
from reportes.financiero_forms import REPORTES


def _huella(filas):
    datos = json.dumps(sorted(filas), ensure_ascii=False, separators=(',', ':'), default=str)
    return hashlib.sha256(datos.encode()).hexdigest()


def resumen_paridad(escenario):
    with escenario.reloj_acotado():
        inscripciones = InscripcionCurso.objects.values_list(
            'matricula__estudiante__codigo_estudiante', 'curso__ciclo__fecha_inicio',
            'curso__materia__codigo_materia', 'estado',
        )
        obligaciones = []
        for fila in Obligacion.objects.select_related('matricula__estudiante', 'concepto'):
            obligaciones.append((
                fila.matricula.estudiante.codigo_estudiante, fila.concepto.nombre, fila.fecha_vencimiento,
                *(format(monto, '.2f') for monto in importes(fila)),
            ))
        totales = []
        for tipo in sorted(REPORTES):
            informe = generar(tipo, {})
            for etiqueta, valor in informe['totales']:
                totales.append((tipo, etiqueta, str(valor) if isinstance(valor, int) else format(valor, '.2f')))
        academicos = [(tipo, etiqueta, valor)
                      for tipo in ('matriculas', 'inscripciones', 'calificaciones', 'estados')
                      for etiqueta, valor in generar_academico(tipo, escenario.directora, {})['totales']]
        modelos = (Matricula, Curso, SesionClase, Asistencia, Calificacion, SolicitudAcademica, Pago,
                   Beca, ConvenioPago, RevisionConvenio, Donacion, SolicitudPadrinazgo, Ingreso, Egreso,
                   Caja, MovimientoCaja)
        cargos = Obligacion.objects.filter(matricula__ciclo__in=escenario.ciclos)
        graduacion = cargos.filter(concepto__referenciaconcepto__clave='GRADUACION')
        ordinarias = cargos.filter(concepto__referenciaconcepto__clave__in=['MATRICULA', 'MENSUALIDAD'])
        cortes = {}
        for nombre, grupo in (('ordinarias', ordinarias), ('graduacion', graduacion)):
            corte = grupo.aggregate(cantidad=Count('pk'), bruto=Sum('monto_original'))
            cortes[nombre] = {'cantidad': corte['cantidad'], 'bruto_usd': format(corte['bruto'] or 0, '.2f')}
        return {
            'cargos_2027': cortes,
            'fecha': str(escenario.referencia),
            'conteos': {modelo._meta.db_table: modelo.objects.count() for modelo in modelos},
            'cursos': dict(Counter(Curso.objects.values_list('estado', flat=True))),
            'convenios': dict(Counter(ConvenioPago.objects.values_list('estado', flat=True))),
            'solventes': sum(solvente(estudiante) for estudiante in escenario.estudiantes),
            'inscripciones': _huella(list(inscripciones)),
            'notas': _huella(list(Calificacion.objects.values_list(
                'inscripcion__matricula__estudiante__codigo_estudiante',
                'inscripcion__curso__ciclo__fecha_inicio',
                'inscripcion__curso__materia__codigo_materia',
                *Calificacion.COMPONENTES,
            ))),
            'saldos': _huella(obligaciones),
            'totales_reportes_academicos': _huella(academicos),
            'totales_reportes_financieros': _huella(totales),
        }
