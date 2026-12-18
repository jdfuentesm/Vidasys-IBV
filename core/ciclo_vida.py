"""Bajas administrativas y eliminación limitada a registros sin dependencias."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from academico.models import Estudiante, Maestro, Materia, PlanAcademico, SolicitudAltaEstudiante
from financiero.models import CategoriaEgreso, CategoriaIngreso, ConceptoCobro

from .auditoria import registrar
from .models import EventoAuditoria, Usuario
from .usuarios_servicios import bloquear_administracion, revocar_sesiones

ENTIDADES = {
    'estudiantes': Estudiante, 'docentes': Maestro, 'materias': Materia,
    'cuentas': Usuario, 'conceptos': ConceptoCobro, 'categorias-ingreso': CategoriaIngreso,
    'categorias-egreso': CategoriaEgreso,
}


def permitido(actor, entidad, accion):
    if not actor.is_authenticated or not actor.is_active:
        return False
    if accion == 'eliminar':
        return actor.rol == 'ADMINISTRADOR'
    if entidad == 'estudiantes':
        return actor.rol in ('DIRECTORA', 'ADMINISTRADOR', 'SECRETARIA')
    return actor.rol == 'ADMINISTRADOR'


def _dependencias(registro):
    if isinstance(registro, (Maestro, Materia)):
        if isinstance(registro, Maestro) and registro.usuario_id:
            return True
        campo = 'maestro' if isinstance(registro, Maestro) else 'materia'
        planes = PlanAcademico.objects.values_list('asignaciones', flat=True).iterator()
        if any(fila.get(campo) == registro.pk for filas in planes for fila in filas):
            return True
    for relacion in registro._meta.related_objects:
        modelo = relacion.related_model
        if modelo is SolicitudAltaEstudiante:
            # La clave de alta queda consumida aunque desaparezca el expediente.
            continue
        if modelo._base_manager.filter(**{relacion.field.name: registro}).exists():
            return True
    return isinstance(registro, Usuario) and EventoAuditoria.objects.filter(
        actor_id_historico=registro.pk,
    ).exists()


@transaction.atomic
def aplicar(actor, entidad, identificador, accion, motivo):
    if accion not in ('baja', 'reactivar', 'eliminar') or not permitido(actor, entidad, accion):
        raise PermissionDenied
    if not motivo.strip():
        raise ValidationError('Indique el motivo de la operación.')
    modelo = ENTIDADES[entidad]
    activos = bloquear_administracion(actor) if modelo is Usuario else ()
    registro = modelo.objects.select_for_update().get(pk=identificador)
    campo = 'estado_cuenta' if modelo is Usuario else 'estado'
    anterior = getattr(registro, campo)
    if modelo is Usuario and accion != 'reactivar' and registro.rol == 'ADMINISTRADOR':
        if registro.is_active and len(activos) <= 1:
            raise ValidationError('Debe permanecer al menos un administrador activo.')
    if accion == 'eliminar':
        if _dependencias(registro):
            raise ValidationError('El registro tiene dependencias. Use la baja para conservar su historial.')
        if modelo is Usuario:
            revocar_sesiones(registro)
        registro.delete()
        nuevo = 'ELIMINADO'
    else:
        femenino = modelo in (Usuario, Materia)
        nuevo = ('INACTIVA' if femenino else 'INACTIVO') if accion == 'baja' else (
            'ACTIVA' if femenino else 'ACTIVO'
        )
        if anterior == nuevo:
            return
        setattr(registro, campo, nuevo)
        registro.save(update_fields=[campo])
        if modelo is Usuario and not registro.is_active:
            revocar_sesiones(registro)
    registrar(actor, 'Administración', accion, modelo._meta.verbose_name, identificador,
              antes={'estado': anterior}, despues={'estado': nuevo}, motivo=motivo)
