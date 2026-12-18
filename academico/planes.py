"""Preparación, validación y confirmación de ofertas académicas por período."""

from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from core.tiempo import ahora
from django.utils import timezone

from core.auditoria import registrar

from .models import CicloAcademico, Curso, Maestro, Materia, PlanAcademico


def _direccion(actor):
    if not actor.is_active or actor.rol != 'DIRECTORA':
        raise PermissionDenied


def _cursos(ciclo):
    return list(Curso.objects.select_for_update().filter(ciclo=ciclo).order_by('pk'))


def _validar_filas(filas, *, completas):
    materias = [fila['materia'] for fila in filas]
    if len(materias) > 6 or len(set(materias)) != len(materias) or (completas and len(materias) != 6):
        raise ValidationError('La programación debe contener seis materias distintas para confirmarse.')
    activas = list(Materia.objects.select_for_update().filter(pk__in=materias, estado='ACTIVA').order_by('pk'))
    docentes = {fila['maestro'] for fila in filas}
    habilitados = list(Maestro.objects.select_for_update().filter(pk__in=docentes, estado='ACTIVO').order_by('pk'))
    if len(activas) != len(materias) or len(habilitados) != len(docentes):
        raise ValidationError('Revise que las materias y los expedientes docentes estén activos.')


def _registrar(actor, objeto, accion, descripcion):
    LogEntry.objects.log_actions(user_id=actor.pk, queryset=[objeto],
                                 action_flag=accion, change_message=descripcion)
    registrar(actor, "Académico", "Confirmar" if objeto.confirmado else "Configurar",
              "Plan académico", objeto.pk, despues={"revision": objeto.revision})


@transaction.atomic
def abrir_periodo(*, actor, ciclo):
    _direccion(actor)
    if ciclo.numero_ciclo not in dict(Materia.CICLOS_FORMATIVOS):
        raise ValidationError('Seleccione un ciclo formativo válido.')
    ciclo.estado = 'INACTIVO'
    if ciclo.fecha_inicio > ciclo.fecha_fin or ciclo.fecha_inicio.year != ciclo.anio:
        raise ValidationError('El período debe tener fechas ordenadas y comenzar en el año indicado.')
    ciclo.full_clean()
    ciclo.save()
    plan = PlanAcademico.objects.create(ciclo=ciclo, modificado_por=actor)
    _registrar(actor, plan, ADDITION, 'Borrador de programación creado.')
    return plan


@transaction.atomic
def guardar_borrador(*, actor, ciclo_id, filas, revision):
    _direccion(actor)
    ciclo = CicloAcademico.objects.select_for_update().get(pk=ciclo_id)
    plan = PlanAcademico.objects.select_for_update().get(ciclo=ciclo)
    if plan.confirmado or plan.revision != revision or _cursos(ciclo):
        raise ValidationError('La programación cambió o ya tiene cursos. Recargue el período.')
    _validar_filas(filas, completas=False)
    plan.asignaciones = filas
    plan.revision += 1
    plan.modificado_por = actor
    plan.save(update_fields=['asignaciones', 'revision', 'modificado_por'])
    _registrar(actor, plan, CHANGE, f'Borrador actualizado a revisión {plan.revision}.')


@transaction.atomic
def confirmar(*, actor, ciclo_id, revision=None):
    _direccion(actor)
    ciclo = CicloAcademico.objects.select_for_update().get(pk=ciclo_id)
    plan = PlanAcademico.objects.select_for_update().filter(ciclo=ciclo).first()
    cursos = _cursos(ciclo)
    if plan is None:
        # Una oferta histórica/provisional puede adoptarse con sus cursos intactos.
        if revision is not None:
            raise ValidationError('La programación cambió. Recargue el período.')
        filas = [{'materia': curso.materia_id, 'maestro': curso.maestro_id,
                  'modalidad': curso.modalidad, 'horario': curso.horario or ''} for curso in cursos]
        _validar_filas(filas, completas=True)
        plan = PlanAcademico.objects.create(ciclo=ciclo, asignaciones=filas, modificado_por=actor)
        if ciclo.estado not in ('ACTIVO', 'CERRADO'):
            raise ValidationError('La oferta existente debe estar activa o cerrada para adoptarse.')
    else:
        if plan.confirmado or plan.revision != revision or cursos or ciclo.matriculas.exists():
            raise ValidationError('La programación cambió o ya está confirmada. Recargue el período.')
        _validar_filas(plan.asignaciones, completas=True)
        for fila in plan.asignaciones:
            Curso.objects.create(
                ciclo=ciclo, materia_id=fila['materia'], maestro_id=fila['maestro'],
                fecha_inicio=ciclo.fecha_inicio, fecha_fin=ciclo.fecha_fin,
                modalidad=fila['modalidad'], horario=fila['horario'], estado='ACTIVO',
            )
        ciclo.estado = 'ACTIVO'
        ciclo.save(update_fields=['estado'])
    plan.confirmado = ahora()
    plan.confirmado_por = actor
    plan.save(update_fields=['confirmado', 'confirmado_por'])
    _registrar(actor, plan, CHANGE, f'Programación confirmada en revisión {plan.revision}.')
    return plan
