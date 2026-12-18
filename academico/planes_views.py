from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .docencia import tiene_cuenta_docente
from . import planes
from .models import CicloAcademico, Maestro, Materia, PlanAcademico


class PeriodoForm(forms.ModelForm):
    class Meta:
        model = CicloAcademico
        fields = ('nombre', 'numero_ciclo', 'anio', 'fecha_inicio', 'fecha_fin')
        widgets = {campo: forms.DateInput(attrs={'type': 'date'})
                   for campo in ('fecha_inicio', 'fecha_fin')}

    numero_ciclo = forms.TypedChoiceField(choices=Materia.CICLOS_FORMATIVOS, coerce=int)


class DocenteDisponible(forms.ModelChoiceField):
    def label_from_instance(self, maestro):
        return str(maestro) if tiene_cuenta_docente(maestro) else f'{maestro} · Sin acceso docente'


class AsignacionForm(forms.Form):
    materia = forms.ModelChoiceField(queryset=Materia.objects.filter(estado='ACTIVA').order_by('nombre'))
    maestro = DocenteDisponible(label='Docente', queryset=Maestro.objects.filter(estado='ACTIVO')
                               .select_related('usuario').order_by('apellidos', 'nombres'))
    modalidad = forms.ChoiceField(choices=[('', 'Seleccione'), ('PRESENCIAL', 'Presencial'), ('VIRTUAL', 'Virtual')])
    horario = forms.CharField(required=False, max_length=150)


AsignacionesForm = forms.formset_factory(AsignacionForm, extra=0, max_num=6, min_num=6,
                                        validate_max=True, absolute_max=6, can_delete=True, can_delete_extra=False)


@login_required
@require_http_methods(['GET', 'POST'])
def programacion(request, ciclo_id=None):
    if request.user.rol != 'DIRECTORA' or not request.user.is_active:
        raise PermissionDenied
    ciclo = get_object_or_404(CicloAcademico, pk=ciclo_id) if ciclo_id else None
    plan = PlanAcademico.objects.filter(ciclo=ciclo).first() if ciclo else None
    accion = request.POST.get('accion')
    periodo = PeriodoForm(request.POST if accion == 'abrir' and ciclo is None else None)
    formset = AsignacionesForm(
        request.POST if accion == 'guardar' and plan and not plan.confirmado else None,
        initial=plan.asignaciones if plan else None,
    )
    if plan and not plan.confirmado:
        # Permite guardar hasta seis filas sin exigir que el borrador esté completo.
        for formulario in formset:
            formulario.empty_permitted = True
    try:
        if ciclo is None and accion == 'abrir' and periodo.is_valid():
            creado = planes.abrir_periodo(actor=request.user, ciclo=periodo.save(commit=False))
            return redirect('plan_periodo', ciclo_id=creado.ciclo_id)
        if ciclo and accion == 'guardar' and plan and not plan.confirmado and formset.is_valid():
            filas = [{'materia': fila['materia'].pk, 'maestro': fila['maestro'].pk,
                      'modalidad': fila['modalidad'], 'horario': fila['horario']}
                     for fila in formset.cleaned_data if fila and not fila.get('DELETE')]
            planes.guardar_borrador(actor=request.user, ciclo_id=ciclo.pk, filas=filas,
                                   revision=_revision(request))
            return redirect('plan_periodo', ciclo_id=ciclo.pk)
        if ciclo and accion == 'confirmar':
            planes.confirmar(actor=request.user, ciclo_id=ciclo.pk, revision=_revision(request))
            return redirect('plan_periodo', ciclo_id=ciclo.pk)
    except ValidationError as error:
        for mensaje in error.messages:
            messages.error(request, mensaje)
    except IntegrityError:
        messages.error(request, 'Ya existe una programación para ese ciclo y fecha de inicio.')
    cursos = list(ciclo.cursos.select_related('materia', 'maestro__usuario')) if ciclo else []
    for curso in cursos:
        curso.acceso_docente = tiene_cuenta_docente(curso.maestro)
    return render(request, 'academico/programacion.html', {
        'cursos': cursos,
        'periodo_form': periodo, 'formset': formset, 'ciclo': ciclo, 'plan': plan,
        'ciclos': CicloAcademico.objects.order_by('-fecha_inicio', 'numero_ciclo').select_related('plan'),
    })


def _revision(request):
    valor = request.POST.get('revision')
    if valor is None:
        return None
    return forms.IntegerField(min_value=1, max_value=2147483647).clean(valor)
