"""Reloj compartido por las solicitudes de una instancia DEMO autorizada."""
from calendar import monthrange
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django import forms
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ImproperlyConfigured
from django.db import connection, transaction
from django.db.models import Max
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from academico.models import Calificacion, CicloAcademico, Estudiante, InscripcionCurso, SesionClase
from core.auditoria import registrar
from core.models import RelojDemo
from core.tiempo import usar_instante
from financiero.models import Caja, Egreso, Ingreso, Pago, Tarifa

ZONA = ZoneInfo('America/El_Salvador')
PERFILES = {'demo_institucional.settings_local': 'sqlite',
            'config.settings_demo_institucional_pg': 'postgresql'}


def habilitado():
    return (getattr(settings, 'RELOJ_DEMO', False)
            and PERFILES.get(settings.SETTINGS_MODULE) == connection.vendor)


class RelojInstitucional:
    def __init__(self, get_response):
        if not habilitado():
            raise ImproperlyConfigured('Reloj institucional habilitado fuera de capacitación.')
        self.get_response = get_response

    def __call__(self, request):
        with transaction.atomic():
            lectura = request.method in ('GET', 'HEAD', 'OPTIONS')
            if lectura and connection.vendor == 'postgresql' and not connection.savepoint_ids:
                with connection.cursor() as cursor:
                    cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            reloj, _ = RelojDemo.objects.get_or_create(pk=1, defaults={'instante': piso_precargado})
            if not lectura:
                reloj = RelojDemo.objects.select_for_update().get(pk=1)
            request.reloj_demo = reloj
            instante = reloj.instante
            if connection.vendor == 'postgresql' and instante:
                # El perfil verifica TLS, instancia y rol antes de abrir esta conexión.
                with connection.cursor() as cursor:
                    cursor.execute("SELECT set_config('vidasys.fecha_demo', %s, true)",
                                   [str(instante.astimezone(ZONA).date())])
            with usar_instante(instante):
                respuesta = self.get_response(request)
            if respuesta.status_code >= 500:
                transaction.set_rollback(True)
            return respuesta


def piso_precargado():
    # Una base de capacitación anterior a esta fase puede tener operaciones sin fila de reloj.
    momentos = [modelo.objects.aggregate(ultimo=Max(campo))['ultimo'] for modelo, campo in (
        (Pago, 'fecha_pago'), (Caja, 'fecha_apertura'), (Caja, 'fecha_cierre'),
        (Ingreso, 'fecha_ingreso'), (Egreso, 'fecha_egreso'), (Calificacion, 'fecha_registro'),
    )]
    dias = [
        InscripcionCurso.objects.aggregate(ultimo=Max('fecha_cierre'))['ultimo'],
        SesionClase.objects.filter(estado='IMPARTIDA').aggregate(ultima=Max('fecha'))['ultima'],
    ]
    momentos.extend(datetime.combine(dia, time.min, ZONA) for dia in dias if dia is not None)
    real = timezone.now()
    return max((momento for momento in momentos if momento is not None and momento > real), default=None)



class CambioReloj(forms.Form):
    accion = forms.ChoiceField(choices=[
        ('fecha', 'Establecer fecha y hora'), ('dia', 'Avanzar un día'),
        ('semana', 'Avanzar una semana'), ('mes', 'Avanzar un mes'),
        ('inicio', 'Ir al inicio del ciclo'), ('fin', 'Ir al cierre del ciclo'),
    ])
    destino = forms.DateTimeField(label='Fecha y hora local', required=False,
                                  widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'}))
    ciclo = forms.ModelChoiceField(queryset=CicloAcademico.objects.order_by('fecha_inicio'), required=False)
    revision = forms.IntegerField(widget=forms.HiddenInput)
    confirmar = forms.BooleanField(label='Confirmo el cambio para todos los usuarios de la DEMO')

    def calcular(self, actual):
        accion = self.cleaned_data['accion']
        if accion == 'fecha':
            destino = self.cleaned_data['destino']
            if destino is None:
                self.add_error('destino', 'Indique la fecha y hora.')
            return destino
        if accion in ('inicio', 'fin'):
            ciclo = self.cleaned_data['ciclo']
            if ciclo is None:
                self.add_error('ciclo', 'Seleccione un período.')
                return None
            dia = ciclo.fecha_inicio if accion == 'inicio' else ciclo.fecha_fin
            return datetime.combine(dia, actual.timetz())
        if accion == 'mes':
            anio, mes = divmod(actual.year * 12 + actual.month, 12)
            return actual.replace(year=anio, month=mes + 1, day=min(actual.day, monthrange(anio, mes + 1)[1]))
        return actual + timedelta(days=1 if accion == 'dia' else 7)


def operaciones_existentes():
    # Los catálogos y las cuentas de acceso por sí solos no fijan la fecha inicial.
    return any(modelo.objects.exists() for modelo in (Estudiante, CicloAcademico, Tarifa, Caja, Ingreso, Egreso))


@login_required
@require_http_methods(['GET', 'POST'])
def control(request):
    from core.models import EventoAuditoria
    from core.usuarios_servicios import bloquear_administracion, es_administrador

    if not habilitado() or not es_administrador(request.user):
        raise PermissionDenied
    reloj = request.reloj_demo
    real = timezone.now().astimezone(ZONA)
    actual = (reloj.instante or real).astimezone(ZONA)
    form = CambioReloj(request.POST if request.method == 'POST' else None,
                      initial={'revision': reloj.revision, 'destino': actual})
    if form.is_valid():
        try:
            destino = form.calcular(actual)
        except (ValueError, OverflowError):
            form.add_error('destino', 'La fecha excede el intervalo admitido.')
            destino = None
        if form.cleaned_data.get('revision') != reloj.revision:
            form.add_error(None, 'Otro administrador cambió la fecha. Recargue el control.')
        elif destino is not None and destino < actual and operaciones_existentes():
            form.add_error(None, 'Ya hay operaciones. La fecha institucional solo puede avanzar.')
        elif destino is not None:
            bloquear_administracion(request.user)
            reloj.instante = destino
            reloj.revision += 1
            reloj.save(update_fields=['instante', 'revision'])
            with usar_instante(destino):
                registrar(request.user, 'Capacitación', 'Cambiar fecha', 'Reloj DEMO', reloj.pk,
                          antes={'fecha_simulada': actual.isoformat()},
                          motivo=form.cleaned_data['accion'])
            return redirect('demo_reloj')
    return render(request, 'core/control_temporal_demo.html', {
        'form': form, 'real': real, 'actual': actual,
        'historial': EventoAuditoria.objects.filter(entidad='Reloj DEMO').order_by('-pk')[:30],
    })
