from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from core.auditoria import registrar
from core.usuarios_servicios import bloquear_administracion

from .models import Maestro, Materia


class MateriaForm(forms.ModelForm):
    class Meta:
        model = Materia
        fields = ('codigo_materia', 'nombre')

    def clean_codigo_materia(self):
        codigo = self.cleaned_data['codigo_materia']
        if Materia.objects.exclude(pk=self.instance.pk).filter(codigo_materia__iexact=codigo).exists():
            raise forms.ValidationError('El código ya está registrado.')
        return codigo


class MaestroForm(forms.ModelForm):
    class Meta:
        model = Maestro
        fields = ('nombres', 'apellidos', 'telefono', 'correo', 'pais')


def _catalogo(request, *, modelo, formulario, campos_busqueda, pk=None):
    actor = request.user
    if not actor.is_active or actor.rol not in ('DIRECTORA', 'ADMINISTRADOR'):
        raise PermissionDenied
    edita = actor.rol == 'ADMINISTRADOR'
    maestro = modelo is Maestro
    lista = 'catalogo_maestros' if maestro else 'catalogo_materias'
    detalle = 'catalogo_maestro_editar' if maestro else 'catalogo_materia_editar'
    objeto = get_object_or_404(modelo, pk=pk) if pk else None
    datos = request.POST if request.method == 'POST' else None
    form = formulario(datos, instance=objeto) if edita else None
    if datos is not None:
        if not edita:
            raise PermissionDenied
        try:
            with transaction.atomic():
                bloquear_administracion(actor)
                if pk:
                    objeto = get_object_or_404(modelo.objects.select_for_update(), pk=pk)
                form = formulario(datos, instance=objeto)
                anteriores = {'codigo_materia': objeto.codigo_materia, 'nombre_materia': objeto.nombre} if pk and not maestro else None
                if form.is_valid():
                    registro = form.save(commit=False)
                    if not pk:
                        registro.estado = 'ACTIVO' if maestro else 'ACTIVA'
                        registro.save()
                    elif form.changed_data:
                        registro.save(update_fields=form.changed_data)
                    if not pk or form.changed_data:
                        despues = ({'campos': form.changed_data} if maestro else
                                   {'codigo_materia': registro.codigo_materia, 'nombre_materia': registro.nombre})
                        registrar(actor, 'Académico', 'Editar' if pk else 'Crear', modelo._meta.verbose_name,
                                  registro.pk, antes=anteriores, despues=despues)
                    messages.success(request, 'Registro actualizado.' if pk else 'Registro incorporado al catálogo.')
                    return redirect(detalle, pk=registro.pk) if maestro or pk else redirect(lista)
        except IntegrityError:
            form.add_error(None, 'El identificador ya está registrado o el catálogo cambió. Revise los datos.')
        if pk:
            objeto.refresh_from_db()
    q = request.GET.get('q', '').strip()[:150]
    registros = modelo.objects.all()
    if q:
        filtro = Q()
        for campo in campos_busqueda:
            filtro |= Q(**{f'{campo}__icontains': q})
        registros = registros.filter(filtro)
    if maestro:
        registros = registros.select_related('usuario').annotate(activos=Count('cursos', filter=Q(cursos__estado='ACTIVO')))
    registros = registros.order_by(*campos_busqueda, 'pk')
    return render(request, 'academico/catalogo.html', {
        'formulario': form, 'objeto': objeto, 'pagina': Paginator(registros, 25).get_page(request.GET.get('page')),
        'q': q, 'maestros': maestro, 'lista': lista, 'detalle': detalle, 'edita': edita,
        'cursos': objeto.cursos.select_related('materia', 'ciclo').order_by('-fecha_inicio', 'pk') if objeto else (),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def materias(request, pk=None):
    return _catalogo(request, modelo=Materia, formulario=MateriaForm, campos_busqueda=('nombre', 'codigo_materia'), pk=pk)


@login_required
@require_http_methods(['GET', 'POST'])
def maestros(request, pk=None):
    return _catalogo(request, modelo=Maestro, formulario=MaestroForm, campos_busqueda=('apellidos', 'nombres'), pk=pk)
