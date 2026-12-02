"""Programación de cohortes nuevas sin modificar cursos ni materias existentes."""

from django import forms
from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from academico.models import CicloAcademico, Curso, Maestro, Materia


class CicloForm(forms.ModelForm):
    class Meta:
        model = CicloAcademico
        fields = ('nombre', 'numero_ciclo', 'anio', 'fecha_inicio', 'fecha_fin', 'estado')
        widgets = {
            'fecha_inicio': forms.DateInput(attrs={'type': 'date'}),
            'fecha_fin': forms.DateInput(attrs={'type': 'date'}),
        }

    numero_ciclo = forms.TypedChoiceField(choices=Materia.CICLOS_FORMATIVOS, coerce=int, label='Ciclo')
    estado = forms.ChoiceField(choices=[('ACTIVO', 'Activo'), ('INACTIVO', 'Inactivo')])

    def clean(self):
        datos = super().clean()
        inicio, fin, anio = (datos.get(campo) for campo in ('fecha_inicio', 'fecha_fin', 'anio'))
        if inicio and fin and (inicio > fin or inicio.year != anio or fin.year != anio):
            self.add_error('fecha_fin', 'Indique un intervalo ordenado dentro del año del ciclo.')
        return datos


class CursoForm(forms.ModelForm):
    class Meta:
        model = Curso
        fields = ('ciclo', 'materia', 'maestro', 'fecha_inicio', 'fecha_fin', 'modalidad', 'horario')
        widgets = CicloForm.Meta.widgets

    ciclo = forms.ModelChoiceField(queryset=CicloAcademico.objects.filter(estado='ACTIVO', plan__isnull=True))
    materia = forms.ModelChoiceField(queryset=Materia.objects.filter(estado='ACTIVA'))
    maestro = forms.ModelChoiceField(queryset=Maestro.objects.filter(
        estado='ACTIVO', usuario__rol='MAESTRO', usuario__estado_cuenta='ACTIVA',
    ))
    modalidad = forms.ChoiceField(choices=[('PRESENCIAL', 'Presencial'), ('VIRTUAL', 'Virtual')])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.estado = 'PROGRAMADO'


@login_required
@require_http_methods(['GET', 'POST'])
def programar(request):
    if not request.user.is_active or request.user.rol != 'DIRECTORA':
        return HttpResponseForbidden('La programación corresponde a Dirección.')
    accion = request.POST.get('accion')
    if request.method == 'POST' and accion == 'estado':
        return _cambiar_estado(request)
    ciclo = CicloForm(request.POST if accion == 'ciclo' else None, prefix='ciclo')
    curso = CursoForm(request.POST if accion == 'curso' else None, prefix='curso')
    if request.method == 'POST' and accion in ('ciclo', 'curso'):
        formulario = ciclo if accion == 'ciclo' else curso
        if formulario.is_valid():
            try:
                with transaction.atomic():
                    if accion == 'curso':
                        configurado = CicloAcademico.objects.select_for_update().get(
                            pk=curso.cleaned_data['ciclo'].pk,
                        )
                        if configurado.estado != 'ACTIVO' or hasattr(configurado, 'plan'):
                            raise ValidationError('El ciclo debe estar activo.')
                        if Curso.objects.filter(ciclo=configurado).count() >= 6:
                            raise ValidationError('El ciclo ya tiene sus seis cursos. Se conserva su historial.')
                        curso.instance.ciclo = configurado
                    formulario.instance.full_clean()
                    objeto = formulario.save()
                    LogEntry.objects.log_actions(
                        user_id=request.user.pk, queryset=[objeto], action_flag=ADDITION,
                        change_message='Programación académica de capacitación.',
                    )
            except ValidationError as error:
                formulario.add_error(None, error)
            except IntegrityError:
                formulario.add_error(None, 'Ya existe una configuración con esos datos.')
            else:
                return redirect('demo_programacion')
    return render(request, 'core/programacion_demo.html', {
        'ciclo_form': ciclo, 'curso_form': curso,
        'ciclos': CicloAcademico.objects.order_by('-anio', 'numero_ciclo').prefetch_related(
            'cursos__maestro', 'cursos__materia',
        ),
    })


def _cambiar_estado(request):
    identificador = request.POST.get('ciclo', '')
    nuevo_estado = request.POST.get('estado')
    if (not identificador.isascii() or not identificador.isdigit()
            or len(identificador) > 18 or nuevo_estado not in ('ACTIVO', 'INACTIVO')):
        return HttpResponseBadRequest('Estado o ciclo inválido.')
    with transaction.atomic():
        ciclo = get_object_or_404(CicloAcademico.objects.select_for_update(), pk=identificador)
        if hasattr(ciclo, 'plan') or ciclo.cursos.exists() or ciclo.matriculas.exists() or ciclo.estado not in ('ACTIVO', 'INACTIVO'):
            messages.error(request, 'El ciclo ya contiene programación o historial. Su estado se conserva.')
        elif ciclo.estado != nuevo_estado:
            ciclo.estado = nuevo_estado
            ciclo.save(update_fields=['estado'])
            LogEntry.objects.log_actions(
                user_id=request.user.pk, queryset=[ciclo], action_flag=CHANGE,
                change_message='Estado de ciclo de capacitación actualizado.',
            )
    return redirect('demo_programacion')
