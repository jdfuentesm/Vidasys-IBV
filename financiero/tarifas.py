"""La fecha de emisión del calendario determina ambas versiones."""
from decimal import Decimal

from django import forms
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .calendario import validar
from .models import ConceptoCobro, Tarifa


class TarifaForm(forms.Form):
    concepto = forms.ModelChoiceField(queryset=ConceptoCobro.objects.filter(
        estado__in=['ACTIVO', 'ACTIVA'], nombre__in=['MATRICULA', 'MATRÍCULA', 'MENSUALIDAD']))
    importe = forms.DecimalField(label='Importe en USD', min_value=Decimal('0.01'),
                                 initial=Decimal('10.00'), max_digits=10, decimal_places=2)
    vigencia = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}))
    motivo = forms.CharField(max_length=300, widget=forms.Textarea(attrs={'rows': 2}))

    def clean_vigencia(self):
        fecha = self.cleaned_data['vigencia']
        if fecha < timezone.localdate():
            raise ValidationError('Seleccione hoy o una fecha futura.')
        return fecha


@transaction.atomic
def programar(usuario, concepto, importe, vigencia, motivo):
    if not usuario.is_active or usuario.rol != 'DIRECTORA':
        raise PermissionDenied
    concepto = ConceptoCobro.objects.select_for_update().get(pk=concepto.pk)
    if vigencia < timezone.localdate() or not motivo.strip():
        raise ValidationError('Revise el motivo y la fecha. No se permiten cambios retroactivos.')
    tarifa = Tarifa(concepto=concepto, importe=importe, vigencia=vigencia,
                    responsable=usuario, motivo=motivo)
    tarifa.full_clean()
    tarifa.save()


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
    fecha, _, _, conceptos = validar(ciclo, datos)
    tarifas = resolver(conceptos, fecha)
    alta, mes = [tarifas[c.pk].importe for c in conceptos]
    return f'Matrícula USD {alta:.2f} · Cinco mensualidades de USD {mes:.2f} · Total USD {alta + 5 * mes:.2f}'
