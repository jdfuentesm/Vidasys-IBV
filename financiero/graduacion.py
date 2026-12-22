"""Emisión explícita de derechos tras completar el ciclo IV."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from core.tiempo import fecha_local

from academico.models import CicloAcademico, Curso, Estudiante, InscripcionCurso, Materia, Matricula
from core.auditoria import registrar
from .models import DerechoGraduacion, Obligacion, ReferenciaConcepto, TarifaAplicada
from .tarifas import resolver


def tarifa_graduacion(fecha, *, bloquear=False):
    referencia = ReferenciaConcepto.objects.select_related('concepto').filter(clave='GRADUACION').first()
    if referencia is None or referencia.concepto.estado not in ('ACTIVO', 'ACTIVA'):
        raise ValidationError('Configure el concepto activo de derechos de graduación.')
    concepto = referencia.concepto
    return resolver([concepto], fecha, bloquear=bloquear)[concepto.pk]


def validar_elegibilidad(estudiante, matricula, ciclo, cursos, hoy):
    """Conserva el cierre de IV y comprueba la trayectoria previa por materia."""
    if ciclo.numero_ciclo != 4 or ciclo.fecha_fin > hoy or matricula.estado != 'ACTIVA' or estudiante.estado != 'ACTIVO':
        raise ValidationError('Seleccione el expediente activo con una matrícula activa de ciclo IV ya terminado.')
    materias = {curso.materia_id for curso in cursos}
    aprobadas = set(InscripcionCurso.objects.filter(
        matricula__estudiante=estudiante, curso__ciclo__numero_ciclo=4,
        curso__ciclo__fecha_fin__lte=ciclo.fecha_fin, curso__estado='FINALIZADO',
        estado='APROBADA', fecha_cierre__lte=hoy,
    ).values_list('curso__materia_id', flat=True))
    inscritas = InscripcionCurso.objects.filter(matricula=matricula)
    if (len(cursos) != 6 or len(materias) != 6 or any(curso.estado != 'FINALIZADO' for curso in cursos)
            or not inscritas.exists() or inscritas.exclude(estado='APROBADA', fecha_cierre__lte=hoy).exists()
            or not materias <= aprobadas):
        raise ValidationError('La matrícula debe tener resultados cerrados y las seis materias de cuarto ciclo aprobadas.')
    from academico.antecedentes import aprobaciones_hasta

    aprobadas = aprobaciones_hasta(estudiante, hoy)
    for numero in (1, 2, 3):
        esperadas = set(Materia.objects.filter(numero_ciclo_formativo=numero).values_list('pk', flat=True))
        if len(esperadas) != 6:
            raise ValidationError('Revise el catálogo oficial de los ciclos I, II y III.')
        if not esperadas <= aprobadas:
            raise ValidationError(f'Faltan materias aprobadas y validadas del ciclo {numero} para graduación.')


def evaluar(matricula, fecha):
    ciclo = matricula.ciclo
    validar_elegibilidad(matricula.estudiante, matricula, ciclo, list(Curso.objects.filter(ciclo=ciclo)), fecha)


@transaction.atomic
def emitir(usuario, matricula, *, tarifa_revisada, fecha_revisada):
    if not usuario.is_active or usuario.rol != 'DIRECTORA':
        raise PermissionDenied
    ciclo = CicloAcademico.objects.select_for_update().get(pk=matricula.ciclo_id)
    estudiante = Estudiante.objects.select_for_update().get(pk=matricula.estudiante_id)
    existente = DerechoGraduacion.objects.filter(estudiante=estudiante).first()
    if existente:
        return existente.obligacion, False

    cursos = list(Curso.objects.select_for_update().filter(ciclo=ciclo).order_by('pk'))
    matricula = Matricula.objects.select_for_update().get(pk=matricula.pk)
    hoy = fecha_local()
    validar_elegibilidad(estudiante, matricula, ciclo, cursos, hoy)
    tarifa = tarifa_graduacion(hoy, bloquear=True)
    if tarifa.pk != tarifa_revisada or hoy != fecha_revisada:
        raise ValidationError('La fecha o tarifa cambió. Revise nuevamente antes de emitir.')
    obligacion = Obligacion(matricula=matricula, concepto=tarifa.concepto, descripcion='DERECHOS DE GRADUACIÓN',
                            fecha_emision=hoy, fecha_vencimiento=hoy,
                            monto_original=tarifa.importe, estado='PENDIENTE')
    obligacion.full_clean()
    obligacion.save()
    TarifaAplicada.objects.create(obligacion=obligacion, tarifa=tarifa)
    DerechoGraduacion.objects.create(estudiante=estudiante, obligacion=obligacion, autorizado_por=usuario)
    registrar(usuario, 'Finanzas', 'Emitir', 'Derechos de graduación', obligacion.pk,
              despues={'importe': str(tarifa.importe), 'fecha_emision': str(hoy)})
    return obligacion, True
