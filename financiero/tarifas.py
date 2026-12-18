"""La fecha de emisión del calendario determina ambas versiones."""
from decimal import Decimal

from django import forms
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from core.tiempo import fecha_local
from django.utils import timezone

from core.auditoria import registrar

from .calendario import validar
from .models import ConceptoCobro, Tarifa


class TarifaForm(forms.Form):
    concepto = forms.ModelChoiceField(queryset=ConceptoCobro.objects.filter(
        estado__in=['ACTIVO', 'ACTIVA'], nombre__in=['MATRICULA', 'MATRÍCULA', 'MENSUALIDAD',
                                                     'DERECHOS DE GRADUACIÓN', 'DERECHOS DE GRADUACION']))
    importe = forms.DecimalField(label='Importe en USD', min_value=Decimal('0.01'),
                                 max_digits=10, decimal_places=2)
    vigencia = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}))
    motivo = forms.CharField(max_length=300, widget=forms.Textarea(attrs={'rows': 2}))

    def clean_vigencia(self):
        fecha = self.cleaned_data['vigencia']
        if fecha < fecha_local():
            raise ValidationError('Seleccione hoy o una fecha futura.')
        return fecha


@transaction.atomic
def programar(usuario, concepto, importe, vigencia, motivo):
    if not usuario.is_active or usuario.rol != 'DIRECTORA':
        raise PermissionDenied
    concepto = ConceptoCobro.objects.select_for_update().get(pk=concepto.pk)
    if vigencia < fecha_local() or not motivo.strip():
        raise ValidationError('Revise el motivo y la fecha. No se permiten cambios retroactivos.')
    tarifa = Tarifa(concepto=concepto, importe=importe, vigencia=vigencia,
                    responsable=usuario, motivo=motivo)
    tarifa.full_clean()
    tarifa.save()
    registrar(usuario, 'Finanzas', 'Programar', 'Tarifa', tarifa.pk, motivo=motivo,
              despues={'importe': str(tarifa.importe), 'vigencia': str(tarifa.vigencia)})


def resolver(conceptos, fecha, bloquear=False):
    ids = [c.pk for c in conceptos]
    if bloquear:
        # Mismo bloqueo que programar, en orden estable para ambos conceptos.
        list(ConceptoCobro.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
    versiones = {}
    for tarifa in Tarifa.objects.filter(concepto_id__in=ids, vigencia__lte=fecha).order_by('-vigencia'):
        versiones.setdefault(tarifa.concepto_id, tarifa)
    for concepto in conceptos:
        if concepto.pk not in versiones:
            raise ValidationError(f'Falta tarifa de {concepto} para la emisión del {fecha}. '
                                  'Solicite a Dirección que programe la tarifa en Configuración financiera '
                                  'y revise la fecha de emisión.')
    return versiones


def resumen(ciclo, datos):
    filas = detalle_calendario(ciclo, datos)
    total = sum(fila['importe'] for fila in filas)
    return (f"Matrícula USD {filas[0]['importe']:.2f} · {len(filas) - 1} mensualidades "
            f"de USD {filas[1]['importe']:.2f} · Total USD {total:.2f}")


def detalle_calendario(ciclo, datos, *, bloquear=False):
    emision, matricula, meses, conceptos = validar(ciclo, datos)
    tarifas = resolver(conceptos, emision, bloquear=bloquear)
    return [
        {'concepto': 'Matrícula' if indice == 0 else 'Mensualidad',
         'numero': indice or None, 'emision': emision, 'vencimiento': fecha,
         'importe': tarifa.importe, 'vigencia': tarifa.vigencia}
        for indice, fecha in enumerate([matricula, *meses])
        for tarifa in [tarifas[conceptos[bool(indice)].pk]]
    ]
