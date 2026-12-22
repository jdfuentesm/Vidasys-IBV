"""Registro y emisión de obligaciones de procedencia anterior al arranque."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from academico.models import Estudiante
from core.auditoria import registrar
from core.tiempo import ahora, fecha_local

from .models import Obligacion, SaldoInicial

CAMPOS = ('concepto', 'importe', 'descripcion', 'periodo', 'fecha_origen', 'vencimiento_original',
          'referencia', 'observaciones')


def _permitir(actor, rol):
    if not actor.is_authenticated or not actor.is_active or actor.rol != rol:
        raise PermissionDenied


def _resumen(saldo):
    return {'estado': saldo.estado, 'revision': saldo.revision, 'importe': str(saldo.importe),
            'campos': {'concepto': saldo.concepto_id, 'vencimiento': str(saldo.vencimiento_original)
                       if saldo.vencimiento_original else None}}


@transaction.atomic
def registrar_saldo(actor, estudiante, datos):
    _permitir(actor, 'SECRETARIA')
    estudiante = Estudiante.objects.select_for_update().get(pk=estudiante.pk)
    saldo = SaldoInicial(estudiante=estudiante, registrado_por=actor, registrado_el=ahora(),
                        **{campo: datos[campo] for campo in CAMPOS})
    saldo.full_clean()
    saldo.save()
    registrar(actor, 'Finanzas', 'Crear', 'Saldo inicial', saldo.pk, despues=_resumen(saldo))
    return saldo


def _bloquear(saldo, revision):
    Estudiante.objects.select_for_update().get(pk=saldo.estudiante_id)
    saldo = SaldoInicial.objects.select_for_update().get(pk=saldo.pk)
    if saldo.revision != revision:
        raise ValidationError('El saldo inicial cambió. Revise la versión vigente.')
    return saldo


@transaction.atomic
def corregir(actor, saldo, revision, datos):
    _permitir(actor, 'SECRETARIA')
    saldo = _bloquear(saldo, revision)
    if saldo.estado not in (SaldoInicial.Estado.PENDIENTE, SaldoInicial.Estado.CORREGIR):
        raise ValidationError('Este saldo ya tiene una resolución definitiva.')
    antes = _resumen(saldo)
    for campo in CAMPOS:
        setattr(saldo, campo, datos[campo])
    saldo.estado = SaldoInicial.Estado.PENDIENTE
    saldo.revision += 1
    saldo.full_clean()
    saldo.save()
    registrar(actor, 'Finanzas', 'Corregir', 'Saldo inicial', saldo.pk, antes=antes, despues=_resumen(saldo))
    return saldo


@transaction.atomic
def resolver(actor, saldo, revision, decision, motivo=''):
    _permitir(actor, 'DIRECTORA')
    saldo = _bloquear(saldo, revision)
    if saldo.estado != SaldoInicial.Estado.PENDIENTE:
        raise ValidationError('Solo puede resolver saldos pendientes de validación.')
    motivo = motivo.strip()
    if decision not in (SaldoInicial.Estado.VALIDADO, SaldoInicial.Estado.RECHAZADO, SaldoInicial.Estado.CORREGIR):
        raise ValidationError('Seleccione una resolución válida.')
    if decision != SaldoInicial.Estado.VALIDADO and not motivo:
        raise ValidationError('Indique el motivo de la decisión de Dirección.')
    antes = _resumen(saldo)
    if decision == SaldoInicial.Estado.VALIDADO:
        iguales = Obligacion.de_estudiantes([saldo.estudiante_id]).filter(concepto=saldo.concepto).exclude(estado='ANULADA')
        if saldo.vencimiento_original:
            # Un cargo ordinario con el mismo concepto y vencimiento requiere conciliación.
            if iguales.filter(matricula__isnull=False, fecha_vencimiento=saldo.vencimiento_original).exists():
                raise ValidationError('Concilie la obligación existente de ese concepto y vencimiento antes de autorizar.')
        obligacion = Obligacion(
            estudiante_origen_id=saldo.estudiante_id, concepto=saldo.concepto, descripcion=saldo.descripcion,
            fecha_emision=fecha_local(), fecha_vencimiento=saldo.vencimiento_original,
            monto_original=saldo.importe, estado='PENDIENTE',
        )
        obligacion.full_clean()
        obligacion.save()
        saldo.obligacion = obligacion
        registrar(actor, 'Finanzas', 'Emitir', 'Obligación de saldo inicial', obligacion.pk,
                  despues={'importe': str(saldo.importe), 'fecha_emision': str(obligacion.fecha_emision)})
    saldo.estado = decision
    saldo.motivo_revision = motivo
    saldo.revisado_por = actor
    saldo.revisado_el = ahora()
    saldo.revision += 1
    saldo.full_clean()
    saldo.save()
    registrar(actor, 'Finanzas', saldo.get_estado_display(), 'Saldo inicial', saldo.pk,
              antes=antes, despues=_resumen(saldo))
    return saldo
