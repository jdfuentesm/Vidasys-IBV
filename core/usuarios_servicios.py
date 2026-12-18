"""Operaciones institucionales de cuentas: autorización y cambios atómicos."""
import json

from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.sessions.models import Session
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q

from academico.docencia import ROLES_DOCENTES
from academico.models import Estudiante, Maestro
from .auditoria import registrar
from .models import Usuario


def es_administrador(usuario):
    return usuario.is_authenticated and usuario.is_active and usuario.rol == 'ADMINISTRADOR'


def bloquear_administracion(actor):
    # Bloqueo común y ordenado: dos administradores no pueden desactivar al último a la vez.
    activos = list(Usuario.objects.select_for_update().filter(rol='ADMINISTRADOR', estado_cuenta='ACTIVA').order_by('pk'))
    actual = Usuario.objects.select_for_update().get(pk=actor.pk)
    if not es_administrador(actual):
        raise PermissionDenied('La administración de cuentas requiere un administrador activo.')
    return activos


def validar_identificadores(usuario):
    otros = Usuario.objects.exclude(pk=usuario.pk)
    if otros.filter(Q(numero_usuario__iexact=usuario.numero_usuario) | Q(correo_acceso__iexact=usuario.numero_usuario)).exists():
        raise ValidationError('El número de usuario ya está utilizado como identificador de acceso.')
    if otros.filter(Q(correo_acceso__iexact=usuario.correo_acceso) | Q(numero_usuario__iexact=usuario.correo_acceso)).exists():
        raise ValidationError('El correo ya está utilizado como identificador de acceso.')


def revocar_sesiones(usuario):
    sesiones = Session.objects.filter(expire_date__gt=timezone.now())
    claves = [sesion.pk for sesion in sesiones.iterator()
              if sesion.get_decoded().get('_auth_user_id') == str(usuario.pk)]
    Session.objects.filter(pk__in=claves).delete()


@transaction.atomic
def guardar_cuenta(*, actor, datos, usuario_id=None, password=None):
    activos = bloquear_administracion(actor)
    usuario = Usuario.objects.select_for_update().get(pk=usuario_id) if usuario_id else Usuario()
    nueva = usuario.pk is None
    campos = ('numero_usuario', 'correo_acceso', 'rol', 'estado_cuenta')
    cambios = [campo for campo in campos if getattr(usuario, campo) != datos[campo]]
    antes = {'rol': usuario.rol, 'estado': usuario.estado_cuenta}
    era_admin = usuario.pk and usuario.rol == 'ADMINISTRADOR' and usuario.is_active
    for nombre in ('numero_usuario', 'correo_acceso', 'rol', 'estado_cuenta'):
        setattr(usuario, nombre, datos[nombre])
    if era_admin and (usuario.rol != 'ADMINISTRADOR' or not usuario.is_active) and len(activos) <= 1:
        raise ValidationError('No puede desactivar, bloquear ni cambiar el rol del último administrador activo.')
    if usuario.pk and Estudiante.objects.filter(usuario=usuario).exists() and usuario.rol != 'ESTUDIANTE':
        raise ValidationError('La cuenta está vinculada a un estudiante. No se puede cambiar su rol desde esta pantalla.')
    if usuario.pk and Maestro.objects.filter(usuario=usuario).exists() and usuario.rol not in ROLES_DOCENTES:
        raise ValidationError('La cuenta tiene un perfil docente. Su cambio de rol requiere revisar ese vínculo previamente.')
    validar_identificadores(usuario)
    if not usuario.pk:
        if not password:
            raise ValidationError('Defina una contraseña temporal válida.')
        validate_password(password, usuario)
        usuario.set_password(password)
        usuario.debe_cambiar_password = True
        usuario.is_staff = False
        usuario.is_superuser = False
        usuario.full_clean()
        usuario.save(force_insert=True)
    else:
        # El módulo asigna roles institucionales, nunca permisos de superusuario.
        if usuario.rol != 'ADMINISTRADOR':
            usuario.is_staff = False
            usuario.is_superuser = False
        usuario.full_clean()
        usuario.save(update_fields=['numero_usuario', 'correo_acceso', 'rol', 'estado_cuenta',
                                    'is_staff', 'is_superuser', 'fecha_actualizacion'])
    # El historial pertenece a la misma transacción: un fallo revierte también la cuenta.
    # Solo nombres de campos; nunca claves, hashes ni valores enviados por formulario.
    if 'estado_cuenta' in cambios and not usuario.is_active:
        revocar_sesiones(usuario)
    if nueva or cambios:
        registrar(actor, 'Administración', 'Crear' if nueva else 'Actualizar', 'Cuenta', usuario.pk,
                  antes=None if nueva else antes,
                  despues={'rol': usuario.rol, 'estado': usuario.estado_cuenta},
                  motivo=datos.get('motivo_estado', '') if not nueva else '')
        LogEntry.objects.create(
            user_id=actor.pk,
            content_type=ContentType.objects.get_for_model(Usuario),
            object_id=str(usuario.pk),
            object_repr=str(usuario)[:200],
            action_flag=ADDITION if nueva else CHANGE,
            change_message=json.dumps([{'added': {}}] if nueva else [{'changed': {'fields': cambios}}]),
        )
    return usuario


@transaction.atomic
def vincular_estudiante(*, actor, usuario_id, estudiante_id):
    bloquear_administracion(actor)
    usuario = Usuario.objects.select_for_update().get(pk=usuario_id)
    if usuario.rol != 'ESTUDIANTE':
        raise ValidationError('Solo las cuentas de rol ESTUDIANTE pueden vincularse a expedientes estudiantiles.')
    if Maestro.objects.filter(usuario=usuario).exists():
        raise ValidationError('La cuenta tiene un perfil docente y no puede vincularse como estudiante.')
    estudiante = Estudiante.objects.select_for_update().get(pk=estudiante_id)
    if Estudiante.objects.filter(usuario=usuario).exclude(pk=estudiante.pk).exists():
        raise ValidationError('Esta cuenta ya tiene otro expediente vinculado. No se reasignó ninguna identidad.')
    if estudiante.usuario_id not in (None, usuario.pk):
        raise ValidationError('El expediente seleccionado ya tiene una cuenta vinculada.')
    if estudiante.usuario_id is None:
        estudiante.usuario = usuario
        estudiante.full_clean()
        estudiante.save(update_fields=['usuario'])
    return estudiante


@transaction.atomic
def restablecer_acceso(*, actor, usuario_id, password):
    bloquear_administracion(actor)
    usuario = Usuario.objects.select_for_update().get(pk=usuario_id)
    validate_password(password, usuario)
    usuario.set_password(password)
    usuario.debe_cambiar_password = True
    usuario.save(update_fields=['password', 'debe_cambiar_password', 'fecha_actualizacion'])
    # No reactiva cuentas ni cambia vínculos o roles como efecto secundario.
    return usuario


@transaction.atomic
def cambiar_vinculo_docente(*, actor, usuario_id, maestro_id, retirar=False, motivo=''):
    """Vincula un expediente libre o retira exactamente el vínculo confirmado."""
    bloquear_administracion(actor)
    try:
        usuario = Usuario.objects.select_for_update().get(pk=usuario_id)
        maestro = Maestro.objects.select_for_update().get(pk=maestro_id)
    except (Usuario.DoesNotExist, Maestro.DoesNotExist) as error:
        raise ValidationError('La cuenta o el expediente ya no están disponibles.') from error
    if usuario.rol not in ROLES_DOCENTES:
        raise ValidationError('Seleccione una cuenta con funciones docentes autorizadas.')
    if retirar:
        if maestro.usuario_id != usuario.pk or not motivo.strip():
            raise ValidationError('El vínculo cambió o falta el motivo. Revise el expediente.')
        maestro.usuario = None
    else:
        if not usuario.is_active or maestro.estado != 'ACTIVO':
            raise ValidationError('Active la cuenta y el expediente antes de vincularlos.')
        if maestro.usuario_id == usuario.pk:
            return maestro
        if maestro.usuario_id or Maestro.objects.filter(usuario=usuario).exists() or Estudiante.objects.filter(usuario=usuario).exists():
            raise ValidationError('La cuenta o el expediente ya tiene otro vínculo. Retírelo expresamente si corresponde.')
        maestro.usuario = usuario
    maestro.save(update_fields=['usuario'])
    registrar(actor, 'Administración', 'Desvincular' if retirar else 'Vincular', 'Maestro', maestro.pk,
              antes={'cuenta_id': usuario.pk} if retirar else None,
              despues=None if retirar else {'cuenta_id': usuario.pk}, motivo=motivo)
    return maestro
