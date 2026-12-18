"""Centro de configuración y estado derivado de cada ciclo."""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import render
from django.views.decorators.http import require_safe

from academico.flujo import cursos_del_ciclo
from academico.models import CicloAcademico, Curso
from financiero.calendario import conceptos_institucionales, leer, validar
from financiero.tarifas import resolver


def _diagnosticar(ciclo):
    plan = getattr(ciclo, 'plan', None)
    fases = {'Período': ('Completo', ''), 'Programación': ('Pendiente', '')}
    if plan and not plan.confirmado:
        fases['Programación'] = ('En preparación', 'Dirección debe confirmar la programación.')
    elif plan and plan.confirmado:
        try:
            cursos_del_ciclo(ciclo)
        except ValidationError as error:
            fases['Programación'] = ('Requiere atención', ' '.join(error.messages))
        else:
            fases['Programación'] = ('Completo', '')
    calendario = None
    try:
        calendario = leer(ciclo)
        validar(ciclo, calendario, para_emision=True)
    except ValidationError as error:
        fases['Calendario financiero'] = ('Requiere atención' if calendario else 'Pendiente',
                                         ' '.join(error.messages))
    else:
        fases['Calendario financiero'] = ('Completo', '')
    try:
        fecha = validar(ciclo, calendario)[0] if calendario else ciclo.fecha_inicio
        resolver(conceptos_institucionales(), fecha)
    except ValidationError as error:
        fases['Tarifas'] = ('Requiere atención', ' '.join(error.messages))
    else:
        fases['Tarifas'] = ('Completo', '')
    etapas = [(nombre, *fases[nombre]) for nombre in ('Período', 'Programación', 'Tarifas', 'Calendario financiero')]
    listo = all(estado == 'Completo' for _, estado, _ in etapas) and ciclo.estado == 'ACTIVO'
    return {'ciclo': ciclo, 'etapas': etapas, 'listo': listo}


@login_required
@require_safe
def centro(request):
    rol = request.user.rol
    if not request.user.is_active or rol not in ('DIRECTORA', 'ADMINISTRADOR', 'SECRETARIA'):
        raise PermissionDenied
    ciclos = CicloAcademico.objects.select_related('plan').order_by('-fecha_inicio', 'numero_ciclo')
    return render(request, 'core/configuracion.html', {
        'ofertas': [_diagnosticar(ciclo) for ciclo in ciclos],
        'direccion': rol == 'DIRECTORA',
        'docentes_inactivos': (Curso.objects.filter(estado='ACTIVO').exclude(maestro__estado='ACTIVO')
                               .select_related('ciclo', 'materia', 'maestro').order_by('ciclo_id', 'pk')
                               if rol == 'DIRECTORA' else ()),
        'administra': rol == 'ADMINISTRADOR',
        'configura': rol in ('ADMINISTRADOR', 'DIRECTORA'),
    })
