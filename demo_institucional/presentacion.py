"""Identificación exclusiva de capacitación en HTML y exportaciones CSV."""

import csv
from io import StringIO

TITULO = 'AMBIENTE DEMO — CAPACITACIÓN INSTITUCIONAL'
AVISO = 'Alumnos y operaciones ficticias. Sin validez oficial.'


def contexto_demo(request):
    from .catalogo import PERSONAL
    from .nomina import cargar_nomina

    nombre = ''
    if request.user.is_authenticated and request.user.numero_usuario in dict(PERSONAL):
        nombre = cargar_nomina()['personal'][request.user.numero_usuario]
    from core.tiempo import ahora
    reloj = getattr(request, 'reloj_demo', None)
    return {'demo_fecha': ahora() if reloj else None,
            'demo_puede_simular': reloj is not None and request.user.is_active and request.user.rol == 'ADMINISTRADOR',
            'demo_titulo': TITULO, 'demo_aviso': AVISO, 'demo_nombre_personal': nombre}


class IdentificarExportacionDemo:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code == 200 and response.get('Content-Type', '').startswith('text/csv'):
            texto = StringIO(newline='')
            csv.writer(texto).writerow([TITULO, AVISO])
            response.content = ('\ufeff' + texto.getvalue()).encode('utf-8') + (
                response.content.removeprefix(b'\xef\xbb\xbf')
            )
            if 'Content-Length' in response:
                response['Content-Length'] = str(len(response.content))
        return response
