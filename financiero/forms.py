from datetime import date
from decimal import Decimal

from django import forms

from academico.models import CicloAcademico
from .calendario import conceptos_institucionales, meses_consecutivos, validar
from .models import ConceptoCobro


class PeriodoCicloField(forms.ModelChoiceField):
    def label_from_instance(self, ciclo):
        return (f'{ciclo} · Ciclo {ciclo.numero_ciclo} · '
                f'{ciclo.fecha_inicio:%d/%m/%Y} – {ciclo.fecha_fin:%d/%m/%Y}')


class SelectorPeriodo(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(name, value, label, selected, index, subindex, attrs)
        if hasattr(value, 'instance'):
            opcion['attrs']['data-primer-mes'] = value.instance.fecha_inicio.strftime('%Y-%m')
        return opcion


class CalendarioForm(forms.Form):
    ciclo = PeriodoCicloField(label='Período y ciclo académico', widget=SelectorPeriodo,
                             queryset=CicloAcademico.objects.all().order_by('-anio', 'numero_ciclo'))
    emision = forms.DateField(label='Fecha de emisión', widget=forms.DateInput(attrs={'type': 'date'}))
    matricula = forms.DateField(label='Vencimiento de matrícula', widget=forms.DateInput(attrs={'type': 'date'}))
    primer_mes = forms.RegexField(
        r'^\d{4}-\d{2}$', label='Primera mensualidad', widget=forms.TextInput(attrs={'type': 'month'}),
    )
    dia_mensual = forms.IntegerField(label='Día de vencimiento mensual', min_value=1, max_value=28, initial=10)

    def configuracion(self):
        return self._configuracion

    def clean(self):
        datos = super().clean()
        if self.errors:
            return datos
        ciclo = datos['ciclo']
        if not ciclo.fecha_inicio <= datos['emision'] <= ciclo.fecha_fin:
            self.add_error('emision', 'Seleccione una fecha dentro del período académico.')
        if datos['matricula'] < datos['emision']:
            self.add_error('matricula', 'El vencimiento no puede ser anterior a la emisión.')
        try:
            meses = meses_consecutivos(datos['primer_mes'])
            if date.fromisoformat(f"{meses[0]}-{datos['dia_mensual']:02}") < datos['emision']:
                self.add_error('primer_mes', 'La primera mensualidad no puede vencer antes de la emisión.')
        except ValueError:
            self.add_error('primer_mes', 'Seleccione un mes válido para seis mensualidades consecutivas.')
        if self.errors:
            return datos
        conceptos = conceptos_institucionales()
        self._configuracion = {
            'version': 2, 'concepto_matricula': conceptos[0].pk, 'concepto_mensualidad': conceptos[1].pk,
            'emision': datos['emision'].isoformat(), 'matricula': datos['matricula'].isoformat(),
            'meses': meses, 'dia_mensual': datos['dia_mensual'],
        }
        validar(ciclo, self._configuracion)
        return datos


class ConceptoForm(forms.Form):
    nombre = forms.ChoiceField(choices=[('MATRICULA', 'Matrícula'), ('MENSUALIDAD', 'Mensualidad')])
    abonos = forms.ChoiceField(label='¿Se permiten abonos parciales?', choices=[('', 'Seleccione expresamente'), ('SI', 'Sí'), ('NO', 'No')])


class PagoForm(forms.Form):
    token = forms.CharField(widget=forms.HiddenInput)
    metodo = forms.ChoiceField(label='Método de pago', choices=[('EFECTIVO', 'Efectivo'), ('TRANSFERENCIA', 'Transferencia')])
    referencia = forms.CharField(max_length=100, required=False, label='Referencia del comprobante')

    def __init__(self, *args, filas, **kwargs):
        super().__init__(*args, **kwargs)
        self.obligaciones = []
        for fila in filas:
            o = fila['obligacion']
            if fila['anulada'] or (fila['saldo'] <= 0 and not (self.is_bound and f'importe_{o.pk}' in self.data)):
                continue
            self.obligaciones.append(o)
            self.fields[f'importe_{o.pk}'] = forms.DecimalField(required=False, max_digits=10, decimal_places=2,
                min_value=Decimal('.01'), label=f'{o.concepto.nombre} · {o.fecha_vencimiento:%d/%m/%Y}',
                help_text=f'Saldo financiero USD {fila["saldo"]:.2f}. ' + (f'Padrinazgo reservado USD {fila["reserva_padrinazgo"]:.2f}; a cargo del estudiante USD {max(fila["saldo"]-fila["reserva_padrinazgo"], Decimal("0")):.2f}. ' if fila.get('reserva_padrinazgo') else '') + ('Permite abonos.' if o.concepto.permite_abonos else 'Pago completo de la parte del estudiante obligatorio.'),
                widget=forms.NumberInput(attrs={'step': '.01', 'min': '.01'}))

    def aplicaciones(self):
        return [(o.pk, self.cleaned_data[f'importe_{o.pk}']) for o in self.obligaciones if self.cleaned_data.get(f'importe_{o.pk}') is not None]

    def clean(self):
        datos = super().clean()
        if not self.errors and not self.aplicaciones():
            raise forms.ValidationError('Indique un importe en al menos una obligación.')
        return datos
