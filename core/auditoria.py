"""Registro de hechos institucionales con datos explícitamente permitidos."""

from .models import EventoAuditoria

_CAMPOS = frozenset((
    'estado', 'rol', 'codigo_estudiante', 'fotografia', 'revision', 'importe',
    'vigencia', 'fecha_emision', 'obligaciones', 'cuenta_id', 'codigo_materia', 'nombre_materia', 'campos',
))


def registrar(actor, modulo, accion, entidad, registro, *, antes=None, despues=None,
              motivo='', correlacion=None):
    def permitido(datos):
        return {clave: valor for clave, valor in (datos or {}).items() if clave in _CAMPOS}

    return EventoAuditoria.objects.create(
        actor_id_historico=actor.pk, cuenta=actor.numero_usuario, rol=actor.rol,
        modulo=modulo, accion=accion, entidad=entidad, registro=str(registro),
        antes=permitido(antes), despues=permitido(despues), motivo=motivo[:300],
        correlacion=correlacion,
    )
