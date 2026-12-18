from decimal import Decimal

from django import forms
from core.tiempo import fecha_local
from django.utils import timezone

from academico.models import CicloAcademico
from .calendario import conceptos_institucionales, meses_semestre, validar
from .models import ConceptoCobro


class PeriodoCicloField(forms.ModelChoiceField):
    def label_from_instance(self, ciclo):
        return (f'{ciclo} · Ciclo {ciclo.numero_ciclo} · '
                f'{ciclo.fecha_inicio:%d/%m/%Y} – {ciclo.fecha_fin:%d/%m/%Y}')


class PeriodoCiclosField(forms.ModelMultipleChoiceField):
    label_from_instance = PeriodoCicloField.label_from_instance


class CalendarioForm(forms.Form):
    anio = forms.IntegerField(label='Año del semestre', min_value=1, max_value=9999)
    semestre = forms.TypedChoiceField(choices=((1, 'Enero a mayo'), (8, 'Agosto a diciembre')), coerce=int)
    ciclo = PeriodoCicloField(label='Ciclo académico', queryset=CicloAcademico.objects.order_by('-anio', 'numero_ciclo'))
    adicionales = PeriodoCiclosField(
        label='Otros ciclos con las mismas fechas', required=False,
        queryset=CicloAcademico.objects.order_by('-anio', 'numero_ciclo'),
    )
    dia_mensual = forms.IntegerField(label='Día de vencimiento mensual', min_value=1, max_value=28, initial=15)
    emision = forms.DateField(label='Fecha de emisión especial', required=False,
                              widget=forms.DateInput(attrs={'type': 'date'}))

    def configuracion(self):
        return self._configuracion

    def clean(self):
        datos = super().clean()
        if self.errors:
            return datos
        ciclo = datos['ciclo']
        if datos['anio'] != ciclo.anio:
            self.add_error('anio', 'El año debe coincidir con el ciclo seleccionado.')
            return datos
        emision = datos['emision'] or ciclo.fecha_inicio
        if emision != ciclo.fecha_inicio and not fecha_local() <= emision <= ciclo.fecha_inicio:
            self.add_error('emision', 'La emisión especial debe ser de hoy en adelante y hasta el inicio de clases.')
            return datos
        self.ciclos = sorted({ciclo, *datos['adicionales']}, key=lambda seleccionado: seleccionado.pk)
        if any((otro.anio, otro.fecha_inicio, otro.fecha_fin) !=
               (ciclo.anio, ciclo.fecha_inicio, ciclo.fecha_fin) for otro in self.ciclos):
            self.add_error('adicionales', 'Seleccione ciclos del mismo año y con las mismas fechas académicas.')
            return datos
        conceptos = conceptos_institucionales()
        self._configuracion = {
            'version': 3, 'semestre': datos['semestre'],
            'concepto_matricula': conceptos[0].pk, 'concepto_mensualidad': conceptos[1].pk,
            'emision': emision.isoformat(),
            'matricula': ciclo.fecha_inicio.isoformat(),
            'meses': meses_semestre(datos['anio'], datos['semestre']), 'dia_mensual': datos['dia_mensual'],
        }
        validar(ciclo, self._configuracion, para_emision=True)
        return datos


class ConceptoForm(forms.Form):
    nombre = forms.ChoiceField(choices=[('MATRICULA', 'Matrícula'), ('MENSUALIDAD', 'Mensualidad'),
                                      ('GRADUACION', 'Derechos de graduación')])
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
