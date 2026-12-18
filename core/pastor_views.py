"""Única salida para Pastor: agregados autorizados, mismos filtros en HTML/CSV/impresión."""
import csv
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import render
from core.tiempo import ahora, fecha_local
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from academico.models import CicloAcademico
from financiero.lectura import lectura_consistente
from reportes.views import celda_csv
from reportes.financiero_consultas import valor
from .pastor import resumen


class FiltrosSupervision(forms.Form):
    desde=forms.DateField(required=False,label='Desde',widget=forms.DateInput(attrs={'type':'date'},format='%Y-%m-%d'))
    hasta=forms.DateField(required=False,label='Hasta',widget=forms.DateInput(attrs={'type':'date'},format='%Y-%m-%d'))
    ciclo=forms.ModelChoiceField(queryset=CicloAcademico.objects.order_by('-anio','numero_ciclo','pk'),required=False,label='Ciclo',empty_label='Todos los ciclos')
    def clean(self):
        datos=super().clean()
        if datos.get('desde') and datos.get('hasta') and datos['desde']>datos['hasta']:
            raise forms.ValidationError('La fecha inicial no puede ser posterior a la final.')
        return datos


@never_cache
@login_required
@require_safe
def panel(request):
    if not request.user.is_active or request.user.rol!='PASTOR_PRINCIPAL':
        return HttpResponseForbidden('Supervisión institucional exclusiva del Pastor Principal activo.')
    permitidos={'desde','hasta','ciclo','formato'}
    if set(request.GET)-permitidos or any(len(request.GET.getlist(k))!=1 for k in request.GET):
        return HttpResponseBadRequest('Use únicamente los filtros de período y ciclo del panel.')
    formato=request.GET.get('formato','html')
    if formato not in ('html','csv','imprimir'):
        return HttpResponseBadRequest('Formatos disponibles: HTML, CSV e impresión de agregados.')
    parametros=request.GET.copy();parametros.pop('formato',None)
    if not any(k in parametros for k in ('desde','hasta')):
        hoy=fecha_local();parametros['desde']=hoy.replace(day=1).isoformat();parametros['hasta']=hoy.isoformat()
    form=FiltrosSupervision(parametros)
    contexto={'titulo':'Supervisión institucional','generado':ahora(),'imprimir':formato=='imprimir'}
    try:
        with lectura_consistente():
            valido=form.is_valid();contexto['form_html']=form.as_div()
            if not valido:
                # Un CSV inválido tampoco contiene agregados parciales.
                return render(request,'core/pastor.html',contexto,status=400)
            datos=resumen(request.user,form.cleaned_data)
            alcance=[('Desde',str(form.cleaned_data['desde'] or 'Sin límite')),('Hasta',str(form.cleaned_data['hasta'] or 'Sin límite')),
                     ('Ciclo',str(form.cleaned_data['ciclo'] or 'Todos los ciclos'))]
    except DatabaseError:
        contexto.pop('form_html',None)
        contexto['error']='No se pudo consultar el resumen completo. Intente nuevamente; no se muestran cifras parciales.'
        return render(request,'core/pastor.html',contexto,status=503)
    if formato=='csv':
        respuesta=HttpResponse(content_type='text/csv; charset=utf-8')
        respuesta['Content-Disposition']='attachment; filename="vidasys-supervision-agregada.csv"'
        respuesta.write('\ufeff');writer=csv.writer(respuesta)
        def escribir(fila):writer.writerow([celda_csv(valor(c)) for c in fila])
        escribir(['Supervisión institucional · solo información agregada'])
        for fila in alcance:escribir(fila)
        for bloque in datos:
            escribir([bloque['titulo']]);escribir([bloque['nota']])
            for fila in bloque['filas']:escribir(fila)
        return respuesta
    contexto.update(bloques=datos,alcance=alcance,parametros=parametros.urlencode())
    return render(request,'core/pastor.html',contexto)
