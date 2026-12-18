from django import forms
from django.contrib.auth.password_validation import validate_password, password_validators_help_text_html

from academico.models import Estudiante, Maestro
from .models import Usuario


class CuentaForm(forms.ModelForm):
    correo_acceso = forms.EmailField(max_length=150, label='Correo de acceso')
    motivo_estado = forms.CharField(label='Motivo del cambio de estado', max_length=300, required=False)
    confirmar_estado = forms.BooleanField(label='Confirmo el cambio de estado de la cuenta', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.fields.pop('motivo_estado')
            self.fields.pop('confirmar_estado')

    def clean(self):
        datos = super().clean()
        if self.instance.pk and 'estado_cuenta' in self.changed_data:
            if not datos.get('motivo_estado'):
                self.add_error('motivo_estado', 'Explique el cambio de estado.')
            if not datos.get('confirmar_estado'):
                self.add_error('confirmar_estado', 'Confirme el cambio de estado.')
        return datos

    class Meta:
        model = Usuario
        fields = ('numero_usuario', 'correo_acceso', 'rol', 'estado_cuenta')
        labels = {'numero_usuario': 'Número de usuario', 'estado_cuenta': 'Estado de cuenta'}


class AltaCuentaForm(CuentaForm):
    password1 = forms.CharField(label='Contraseña temporal', strip=False, widget=forms.PasswordInput(attrs={'autocomplete':'new-password'}), help_text=password_validators_help_text_html())
    password2 = forms.CharField(label='Confirmar contraseña temporal', strip=False, widget=forms.PasswordInput(attrs={'autocomplete':'new-password'}))

    def clean(self):
        datos = super().clean()
        if datos.get('password1') and datos.get('password2'):
            if datos['password1'] != datos['password2']:
                self.add_error('password2', 'Las contraseñas no coinciden.')
            else:
                prueba = Usuario(**{k:datos[k] for k in self.Meta.fields if k in datos})
                validate_password(datos['password1'], prueba)
        return datos


class VinculoEstudianteForm(forms.Form):
    estudiante = forms.ModelChoiceField(queryset=Estudiante.objects.none(), label='Expediente verificado')
    confirmar = forms.BooleanField(label='He verificado que esta cuenta corresponde a la persona del expediente seleccionado.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Selección explícita, nunca coincidencias por nombre o correo.
        self.fields['estudiante'].queryset = Estudiante.objects.order_by('apellidos', 'nombres', 'pk')


class VinculoDocenteForm(forms.Form):
    maestro = forms.ModelChoiceField(queryset=Maestro.objects.none())
    cuenta = forms.ModelChoiceField(queryset=Usuario.objects.none())
    confirmar = forms.BooleanField(label='Confirmo que verifiqué la identidad y el vínculo')
    motivo = forms.CharField(max_length=300, required=False)

    def __init__(self, *args, maestro=None, cuenta=None, vinculado=None, **kwargs):
        super().__init__(*args, **kwargs)
        from academico.docencia import ROLES_DOCENTES

        if vinculado:
            maestro, cuenta = vinculado, vinculado.usuario
            self.fields['motivo'].required = True
        self.fields['maestro'].queryset = (
            Maestro.objects.filter(pk=maestro.pk) if maestro else
            Maestro.objects.filter(usuario__isnull=True, estado='ACTIVO').order_by('apellidos', 'nombres')
        )
        self.fields['cuenta'].queryset = (
            Usuario.objects.filter(pk=cuenta.pk) if cuenta else
            Usuario.objects.filter(rol__in=ROLES_DOCENTES, estado_cuenta='ACTIVA',
                                   perfil_maestro__isnull=True).order_by('numero_usuario')
        )
        for nombre, objeto in (('maestro', maestro), ('cuenta', cuenta)):
            if objeto:
                self.fields[nombre].initial = objeto.pk
                self.fields[nombre].disabled = True
