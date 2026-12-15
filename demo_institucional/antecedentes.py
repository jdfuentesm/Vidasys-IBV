"""Antecedentes locales mediante matrícula, cierre y cobros institucionales."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from academico import flujo
from academico.models import Asistencia, Calificacion, CicloAcademico, Curso, Materia
from core.models import Usuario
from financiero import caja, calendario, convenios
from financiero.consultas import solvente
from financiero.models import ConceptoCobro
from financiero.servicios import registrar_pago, reservar_recibo

from .catalogo import MATERIAS
from .semilla import mes


def completar_escenarios_locales(escenario):
    """Completa casos específicos F10 después de conciliar el escenario base."""
    from simulacion.generador import verificar_memoria

    verificar_memoria()
    return _completar_escenarios(escenario)


def _completar_escenarios(escenario):
    reloj_original = escenario.reloj
    inicio, fin = date(2026, 7, 1), date(2026, 12, 31)

    def fecha_simulada(fecha):
        escenario.reloj = timezone.make_aware(datetime.combine(fecha, time(12)))

    try:
        with transaction.atomic(), escenario.reloj_acotado(), calendario.legado_sintetico():
            oficio = Usuario.objects.get(numero_usuario='demo-secretaria-local')
            conceptos = {
                concepto.nombre: concepto.pk for concepto in ConceptoCobro.objects.all()
            }
            fecha_simulada(inicio)
            grupos = []
            for grupo, numero in enumerate((1, 3)):
                ciclo = CicloAcademico.objects.create(
                    nombre=f'DEMO provisional · Antecedentes · Ciclo {numero}',
                    numero_ciclo=numero, anio=2026, fecha_inicio=inicio, fecha_fin=fin, estado='ACTIVO',
                )
                calendario.guardar(ciclo, {
                    'emision': str(inicio), 'matricula': str(inicio + timedelta(days=9)),
                    'meses': [mes(inicio, n).strftime('%Y-%m') for n in range(1, 6)],
                    'concepto_matricula': conceptos['MATRICULA'],
                    'concepto_mensualidad': conceptos['MENSUALIDAD'],
                })
                cursos = []
                asignaciones = [(codigo, docente) for codigo, _, docente, n in MATERIAS if n == numero]
                for indice, (codigo, docente) in enumerate(asignaciones):
                    curso = Curso.objects.create(
                        ciclo=ciclo, materia=Materia.objects.get(codigo_materia=codigo),
                        maestro=escenario.maestros[docente], fecha_inicio=inicio, fecha_fin=fin,
                        modalidad='PRESENCIAL', estado='ACTIVO',
                    )
                    propuesta = flujo.propuesta(inicio + timedelta(days=7), 'semanal',
                                                time(8 + indice + grupo * 6), 60)
                    flujo.guardar_calendario(curso.pk, curso.maestro.usuario, propuesta,
                                             flujo.firma_calendario(curso, []))
                    cursos.append(curso)
                matriculas = []
                for estudiante in escenario.estudiantes[grupo * 20:(grupo + 1) * 20]:
                    estudiante.fecha_ingreso = inicio
                    estudiante.save(update_fields=['fecha_ingreso'])
                    matricula, _, _ = flujo.matricular(
                        estudiante=estudiante, ciclo=ciclo, fecha_matricula=inicio,
                        numero_matricula=f'DEMO-2026-{estudiante.codigo_estudiante[-3:]}',
                        observaciones='Antecedente ficticio de capacitación.',
                    )
                    matriculas.append(matricula)
                grupos.append((ciclo, cursos, matriculas))

            for ciclo, cursos, _ in grupos:
                for curso in cursos:
                    sesiones = list(curso.sesiones.order_by('numero_clase'))
                    for sesion in sesiones:
                        fecha_simulada(sesion.fecha)
                        flujo.actualizar_sesion(
                            curso.pk, sesion.pk, curso.maestro.usuario,
                            dict(fecha=sesion.fecha, hora_inicio=sesion.hora_inicio,
                                 hora_fin=sesion.hora_fin, estado='IMPARTIDA'),
                            flujo.firma_calendario(curso, sesiones),
                        )
                        sesion.refresh_from_db()
                        for inscripcion in curso.inscripciones.all():
                            Asistencia.objects.create(inscripcion=inscripcion, sesion=sesion,
                                                      estado_asistencia='PRESENTE')
                    for inscripcion in curso.inscripciones.all():
                        componentes = {
                            campo: limite * Decimal('.90') for campo, limite
                            in Calificacion.LIMITES_COMPONENTES.items()
                        }
                        Calificacion.objects.create(inscripcion=inscripcion, **componentes)
                    flujo.cerrar_curso(curso.pk, curso.maestro.usuario, flujo.firma_cierre(curso, sesiones))
                ciclo.estado = 'CERRADO'
                ciclo.save(update_fields=['estado'])

            fecha_simulada(fin)
            caja_historica = caja.abrir(usuario=oficio, clave=escenario.clave(), fondo='0')
            for _, _, matriculas in grupos:
                for matricula in matriculas:
                    estudiante = matricula.estudiante
                    registrar_pago(
                        usuario=oficio, estudiante=estudiante, token=reservar_recibo(oficio, estudiante),
                        metodo='TRANSFERENCIA', referencia=str(escenario.clave()),
                        aplicaciones=[(obligacion.pk, obligacion.monto_original)
                                      for obligacion in matricula.obligaciones.order_by('pk')],
                    )
                    if not solvente(estudiante):
                        raise AssertionError('Las obligaciones históricas deben quedar conciliadas.')
            cierre = dict(usuario=oficio, caja_id=caja_historica.pk, contado=Decimal('0'),
                          observaciones='Transferencias históricas ficticias conciliadas.')
            _, revision = caja.preparar_cierre(**cierre)
            caja.cerrar(**cierre, revision=revision)

            escenario.reloj = reloj_original
            contrato = next(contrato['modelo'] for contrato in escenario.contratos if contrato['n'] == 36)
            datos = dict(usuario=escenario.directora, convenio_id=contrato.pk,
                         motivo='Cuotas ficticias vencidas para práctica.', clave=escenario.clave())
            revision = convenios.declarar_incumplimiento(**datos)['revision']
            convenios.declarar_incumplimiento(**datos, revision=revision, confirmar=True)
    finally:
        escenario.reloj = reloj_original
    return {'matriculas_historicas': 40, 'cursos_historicos': 12, 'pagos_historicos': 40,
            'convenios_declarados_incumplidos': 1}
