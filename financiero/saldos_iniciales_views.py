from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from academico.antecedentes import _autorizar
from academico.models import Estudiante

from . import saldos_iniciales
from .models import SaldoInicial


class DatosSaldo(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['concepto'].empty_label = 'Seleccione el concepto'

    class Meta:
        model = SaldoInicial
        fields = saldos_iniciales.CAMPOS
        labels = {'descripcion': 'Descripción del cargo anterior', 'referencia': 'Referencia documental',
                  'fecha_origen': 'Fecha de origen documentada', 'vencimiento_original': 'Vencimiento original'}
        widgets = {campo: forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})
                   for campo in ('fecha_origen', 'vencimiento_original')}
        help_texts = {'vencimiento_original': 'Si no consta, deje en blanco. Podrá cobrarse sin afectar la solvencia.',
                      'fecha_origen': 'Si no consta el día exacto, documente el período y el respaldo.'}


class CorreccionSaldo(DatosSaldo):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)


class DecisionSaldo(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    decision = forms.ChoiceField(choices=SaldoInicial.Estado.choices[1:], label='Decisión')
    motivo = forms.CharField(max_length=300, required=False)


@login_required
@require_http_methods(['GET', 'POST'])
def saldos(request, estudiante_id, saldo_id=None):
    _autorizar(request.user, 'SECRETARIA', 'DIRECTORA', 'ADMINISTRADOR')
    estudiante = get_object_or_404(Estudiante, pk=estudiante_id)
    saldo = get_object_or_404(estudiante.saldos_iniciales, pk=saldo_id) if saldo_id else None
    datos = request.POST if request.method == 'POST' else None
    formulario = None
    if request.user.rol == 'SECRETARIA':
        if saldo is None:
            formulario = DatosSaldo(datos)
        elif saldo.estado in (SaldoInicial.Estado.PENDIENTE, SaldoInicial.Estado.CORREGIR):
            formulario = CorreccionSaldo(datos, instance=saldo, initial={'revision': saldo.revision})
    elif request.user.rol == 'DIRECTORA' and saldo and saldo.estado == SaldoInicial.Estado.PENDIENTE:
        formulario = DecisionSaldo(datos, initial={'revision': saldo.revision})
    if request.method == 'POST':
        if formulario is None:
            raise PermissionDenied
        if formulario.is_valid():
            campos = formulario.cleaned_data
            try:
                if saldo is None:
                    saldo = saldos_iniciales.registrar_saldo(request.user, estudiante, campos)
                elif request.user.rol == 'DIRECTORA':
                    saldo = saldos_iniciales.resolver(request.user, saldo, campos['revision'],
                                                     campos['decision'], campos['motivo'])
                else:
                    saldo = saldos_iniciales.corregir(request.user, saldo, campos['revision'], campos)
            except ValidationError as error:
                formulario.add_error(None, ' '.join(error.messages))
                if saldo:
                    saldo.refresh_from_db()
            else:
                return redirect('antecedentes_saldo', estudiante_id=estudiante.pk, saldo_id=saldo.pk)
    return render(request, 'financiero/saldos_iniciales.html', {
        'estudiante': estudiante, 'saldo': saldo, 'formulario': formulario,
        'historial': estudiante.saldos_iniciales.order_by('-pk'),
    })
