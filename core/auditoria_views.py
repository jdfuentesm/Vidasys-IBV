import csv

from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from .models import EventoAuditoria


class FiltrosAuditoria(forms.Form):
    q = forms.CharField(required=False, max_length=64, label="Buscar cuenta, acción o registro")
    desde = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    hasta = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    cuenta = forms.CharField(required=False, max_length=30)
    rol = forms.CharField(required=False, max_length=30)
    modulo = forms.CharField(required=False, max_length=30)
    accion = forms.CharField(required=False, max_length=40)
    registro = forms.CharField(required=False, max_length=64)
    resultado = forms.CharField(required=False, max_length=15)


@login_required
@require_safe
def bitacora(request, evento_id=None):
    if not request.user.is_active or request.user.rol not in ('DIRECTORA', 'ADMINISTRADOR'):
        raise PermissionDenied
    eventos = EventoAuditoria.objects.all()
    if evento_id:
        return render(request, 'core/auditoria.html', {'evento': get_object_or_404(eventos, pk=evento_id)})
    filtros = FiltrosAuditoria(request.GET)
    if filtros.is_valid():
        for clave, valor in filtros.cleaned_data.items():
            if not valor:
                continue
            if clave == 'q':
                eventos = eventos.filter(Q(cuenta__icontains=valor) | Q(accion__icontains=valor)
                                         | Q(registro__icontains=valor) | Q(entidad__icontains=valor))
                continue
            campo = {'desde': 'fecha__date__gte', 'hasta': 'fecha__date__lte'}.get(clave, f'{clave}__iexact')
            eventos = eventos.filter(**{campo: valor})
    else:
        eventos = eventos.none()
    if request.GET.get('formato') == 'csv':
        from reportes.views import celda_csv
        salida = HttpResponse(content_type='text/csv; charset=utf-8')
        salida['Content-Disposition'] = 'attachment; filename="auditoria-institucional.csv"'
        salida['Cache-Control'] = 'private, no-store'
        salida.write('\ufeff')
        escritor = csv.writer(salida)
        campos = ('fecha', 'cuenta', 'rol', 'modulo', 'accion', 'entidad', 'registro', 'resultado')
        escritor.writerow(campos)
        for fila in eventos.values_list(*campos).iterator():
            escritor.writerow([celda_csv(str(valor)) for valor in fila])
        return salida
    parametros = request.GET.copy()
    parametros.pop('page', None)
    parametros.pop('formato', None)
    return render(request, 'core/auditoria.html', {
        'filtros': filtros, 'pagina': Paginator(eventos, 30).get_page(request.GET.get('page')),
        'parametros': parametros.urlencode(),
    })
