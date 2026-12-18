"""Datos personales; no administra cuentas, docentes ni historial académico."""
from uuid import uuid4

from django import forms
from core.tiempo import fecha_local
from django.utils import timezone

from .fotografias import optimizar
from .models import Estudiante


class EstudianteForm(forms.ModelForm):
    solicitud = forms.UUIDField(required=False, widget=forms.HiddenInput, initial=uuid4)
    fotografia = forms.FileField(
        label='Fotografía', required=False,
        help_text='Opcional. JPEG, PNG o WebP de hasta 5 MB.',
        widget=forms.ClearableFileInput(attrs={'accept': 'image/jpeg,image/png,image/webp',
                                               'data-foto-entrada': ''}),
    )
    retirar_fotografia = forms.BooleanField(label='Retirar fotografía actual', required=False)

    class Meta:
        model = Estudiante
        fields = ('nombres', 'apellidos', 'fecha_nacimiento',
                  'telefono', 'correo', 'direccion', 'fecha_ingreso', 'estado')
        labels = {'fecha_nacimiento': 'Fecha de nacimiento',
                  'telefono': 'Teléfono', 'correo': 'Correo electrónico', 'direccion': 'Dirección',
                  'fecha_ingreso': 'Fecha de ingreso'}
        widgets = {
            'fecha_nacimiento': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'fecha_ingreso': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'direccion': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['estado'].disabled = True
        self.fields['estado'].help_text = 'Use el cambio de estado institucional desde el expediente.'
        if not self.instance.pk or not hasattr(self.instance, 'foto'):
            self.fields.pop('retirar_fotografia')
        if self.instance.pk:
            self.fields['fecha_ingreso'].disabled = True
            self.fields['fecha_ingreso'].help_text = 'Se conserva para proteger el historial.'
        else:
            self.initial.setdefault('fecha_ingreso', fecha_local())
            self.initial.setdefault('estado', 'ACTIVO')

    def clean_fotografia(self):
        archivo = self.cleaned_data['fotografia']
        return optimizar(archivo) if archivo else None

    def clean(self):
        datos = super().clean()
        if datos.get('fotografia') and datos.get('retirar_fotografia'):
            self.add_error('retirar_fotografia', 'Elija retirar o reemplazar la fotografía.')

        nacimiento, ingreso = datos.get('fecha_nacimiento'), datos.get('fecha_ingreso')
        if nacimiento and nacimiento > fecha_local():
            self.add_error('fecha_nacimiento', 'La fecha de nacimiento no puede ser futura.')
        if nacimiento and ingreso and nacimiento > ingreso:
            self.add_error('fecha_nacimiento', 'La fecha de nacimiento debe ser anterior o igual a la fecha de ingreso.')
        return datos
