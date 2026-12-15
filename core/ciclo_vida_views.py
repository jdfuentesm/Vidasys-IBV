from django import forms
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from .ciclo_vida import ENTIDADES, aplicar, permitido


class Confirmacion(forms.Form):
    motivo = forms.CharField(max_length=300, widget=forms.Textarea(attrs={'rows': 3}))
    confirma = forms.BooleanField(label='Confirmo la operación para este registro')


@login_required
@require_safe
def registros(request, entidad):
    if entidad not in ENTIDADES:
        raise Http404
    if not permitido(request.user, entidad, 'baja'):
        raise PermissionDenied
    modelo = ENTIDADES[entidad]
    pagina = Paginator(modelo.objects.order_by('pk'), 30).get_page(request.GET.get('page'))
    return render(request, 'core/ciclo_vida.html', {
        'entidad': entidad, 'pagina': pagina, 'elimina': permitido(request.user, entidad, 'eliminar'),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def operacion(request, entidad, identificador, accion):
    if entidad not in ENTIDADES or accion not in ('baja', 'reactivar', 'eliminar'):
        raise Http404
    if not permitido(request.user, entidad, accion):
        raise PermissionDenied
    registro = get_object_or_404(ENTIDADES[entidad], pk=identificador)
    form = Confirmacion(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        try:
            aplicar(request.user, entidad, identificador, accion, form.cleaned_data['motivo'])
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        except ENTIDADES[entidad].DoesNotExist:
            raise Http404 from None
        except DatabaseError:
            form.add_error(None, 'La operación no pudo completarse. Revise si el registro tiene dependencias.')
        else:
            if entidad == 'cuentas' and identificador == request.user.pk and accion != 'reactivar':
                logout(request)
                return redirect('login')
            messages.success(request, 'Operación registrada.')
            return redirect('registros_institucionales', entidad=entidad)
    return render(request, 'core/ciclo_vida.html', {
        'registro': registro, 'form': form, 'accion': accion, 'entidad': entidad,
    })
