from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from core.auditoria import registrar

from .models import Materia


class MateriaForm(forms.ModelForm):
    class Meta:
        model = Materia
        fields = ('codigo_materia', 'nombre')


@login_required
@require_http_methods(['GET', 'POST'])
def materias(request):
    if not request.user.is_active or request.user.rol not in ('DIRECTORA', 'ADMINISTRADOR'):
        raise PermissionDenied
    edita = request.user.rol == 'ADMINISTRADOR'
    if request.method == 'POST' and not edita:
        raise PermissionDenied
    formulario = MateriaForm(request.POST if request.method == 'POST' else None)
    if formulario.is_valid():
        try:
            with transaction.atomic():
                materia = formulario.save(commit=False)
                materia.estado = 'ACTIVA'
                materia.save()
                registrar(request.user, 'Académico', 'Crear', 'Materia', materia.pk)
        except IntegrityError:
            formulario.add_error('codigo_materia', 'El código ya está registrado.')
        else:
            messages.success(request, 'Materia incorporada al catálogo.')
            return redirect('catalogo_materias')
    return render(request, 'academico/catalogo.html', {
        'formulario': formulario if edita else None,
        'materias': Materia.objects.order_by('nombre', 'pk'),
    })
