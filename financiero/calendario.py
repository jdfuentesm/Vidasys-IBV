"""Configuración explícita por ciclo: archivo local o PostgreSQL compartido."""
import json
import os
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError, ImproperlyConfigured
from django.db import transaction, connection

from academico.models import CicloAcademico
from .models import ConceptoCobro, CalendarioFinanciero, ReferenciaConcepto


_legado_ensayo = ContextVar('calendario_legado_ensayo', default=False)


@contextmanager
def legado_sintetico():
    perfiles = ('academico.test_settings', 'config.settings_ensayo', 'simulacion.settings',
                'demo_institucional.settings_local',
                'config.settings_demo_institucional_pg')
    if settings.SETTINGS_MODULE not in perfiles:
        raise ImproperlyConfigured('El calendario sintético histórico requiere un perfil de ensayo.')
    token = _legado_ensayo.set(True)
    try:
        yield
    finally:
        _legado_ensayo.reset(token)


def permite_legado_sintetico():
    return _legado_ensayo.get()


def meses_consecutivos(primero):
    inicio = date.fromisoformat(f'{primero}-01')
    meses = []
    for desplazamiento in range(6):
        anio, mes = divmod(inicio.year * 12 + inicio.month - 1 + desplazamiento, 12)
        meses.append(date(anio, mes + 1, 1).strftime('%Y-%m'))
    return meses


def meses_semestre(anio, semestre):
    if semestre not in (1, 8):
        raise ValidationError('Seleccione el semestre de enero o agosto.')
    return [date(anio, mes, 1).strftime('%Y-%m') for mes in range(semestre, semestre + 5)]


def conceptos_institucionales():
    claves = ('MATRICULA', 'MENSUALIDAD')
    referencias = ReferenciaConcepto.objects.select_related('concepto').in_bulk(claves)
    if len(referencias) != len(claves) or any(
        ref.concepto.estado not in ('ACTIVO', 'ACTIVA') for ref in referencias.values()
    ):
        raise ValidationError('Vincule o reactive los conceptos institucionales de matrícula y mensualidad.')
    return [referencias[clave].concepto for clave in claves]


def ruta(ciclo):
    return Path(getattr(settings, 'FINANCIERO_CONFIG_DIR', settings.BASE_DIR / '.financiero-local')) / f'ciclo-{ciclo.pk}.json'


def validar(ciclo, datos, *, para_emision=False):
    version = datos.get('version', 1)
    if version not in (1, 2, 3):
        raise ValidationError('Versión de calendario financiero desconocida.')
    if para_emision and version != 3 and not permite_legado_sintetico():
        raise ValidationError('Este calendario histórico se conserva para consulta. Configure un ciclo con el calendario vigente para nuevas matrículas.')
    try:
        emision = date.fromisoformat(datos['emision'])
        matricula = date.fromisoformat(datos['matricula'])
        dia = datos.get('dia_mensual', 15 if version == 3 else 10) if version != 1 else 10
        if not isinstance(dia, int) or not 1 <= dia <= 28:
            raise ValidationError('Seleccione un día de vencimiento del 1 al 28.')
        meses = [date.fromisoformat(f'{mes}-{dia:02}') for mes in datos['meses']]
        conceptos = [ConceptoCobro.objects.get(pk=datos[k]) for k in ('concepto_matricula', 'concepto_mensualidad')]
    except (ValueError, TypeError, KeyError, ConceptoCobro.DoesNotExist) as error:
        raise ValidationError('Complete las fechas y conceptos del calendario financiero.') from error
    cantidad = 6 if version == 2 else 5
    if len(meses) != cantidad or len(set(meses)) != cantidad or meses != sorted(meses):
        raise ValidationError(f'Indique {cantidad} meses diferentes, en orden cronológico.')
    if version == 2:
        try:
            esperados = meses_consecutivos(datos['meses'][0])
        except ValueError:
            raise ValidationError('El intervalo de mensualidades excede las fechas válidas.') from None
        if list(datos['meses']) != esperados:
            raise ValidationError('Las seis mensualidades deben corresponder a meses consecutivos.')
    if version == 3:
        from academico.semestres import clave
        semestre = datos.get('semestre')
        esperado = 1 if clave(ciclo.fecha_inicio).endswith('-01') else 8
        if semestre != esperado or ciclo.anio != ciclo.fecha_inicio.year:
            raise ValidationError('El calendario debe corresponder al semestre institucional de inicio del ciclo.')
        esperados = meses_semestre(ciclo.anio, semestre)
        if list(datos['meses']) != esperados or matricula != ciclo.fecha_inicio:
            raise ValidationError('Mantenga los cinco meses del semestre y el vencimiento de matrícula en el inicio de clases.')
        if para_emision and conceptos != conceptos_institucionales():
            raise ValidationError('El calendario debe utilizar los conceptos institucionales vigentes.')
    if version != 3 and not ciclo.fecha_inicio <= emision <= ciclo.fecha_fin:
        raise ValidationError('La emisión debe quedar dentro de las fechas del ciclo histórico.')
    if version == 1 and any(not ciclo.fecha_inicio <= fecha <= ciclo.fecha_fin for fecha in [matricula, *meses]):
        raise ValidationError('Los vencimientos del calendario histórico deben quedar dentro de las fechas del ciclo.')
    if matricula < emision:
        raise ValidationError('El vencimiento de matrícula no puede ser anterior a la emisión.')
    if any(fecha < emision for fecha in meses):
        raise ValidationError('La primera mensualidad no puede vencer antes de la emisión.')
    nombres = [c.nombre.upper().replace('Í', 'I').strip() for c in conceptos]
    if version == 1 and nombres != ['MATRICULA', 'MENSUALIDAD']:
        raise ValidationError('El calendario histórico tiene conceptos incompatibles.')
    if para_emision and any(c.estado not in ('ACTIVO', 'ACTIVA') for c in conceptos):
        raise ValidationError('Reactive los conceptos registrados en el calendario antes de matricular.')
    return emision, matricula, meses, conceptos


def usa_base_de_datos():
    backend = getattr(settings, 'FINANCIERO_CALENDARIO_BACKEND', 'archivo')
    if backend == 'archivo':
        return False
    if (backend, connection.vendor) not in (('postgresql', 'postgresql'), ('sqlite', 'sqlite')):
        raise ImproperlyConfigured('El almacenamiento del calendario no coincide con el motor de base de datos.')
    return True


def leer(ciclo):
    try:
        datos = (CalendarioFinanciero.objects.get(ciclo_id=ciclo.pk).datos
                 if usa_base_de_datos() else json.loads(ruta(ciclo).read_text()))
    except (FileNotFoundError, ValueError, CalendarioFinanciero.DoesNotExist) as error:
        raise ValidationError('Configure el calendario financiero de este ciclo antes de matricular.') from error
    if datos.get('periodo') != [str(ciclo.fecha_inicio), str(ciclo.fecha_fin)]:
        raise ValidationError('Las fechas del ciclo cambiaron. Revise su calendario financiero.')
    validar(ciclo, datos)
    return datos


def guardar(ciclo, datos, *, prevision=None):
    # Mismo orden de bloqueo que matrícula: serializa configuración y altas.
    with transaction.atomic():
        ciclo = CicloAcademico.objects.select_for_update().get(pk=ciclo.pk)
        validar(ciclo, datos, para_emision=datos.get('version') == 3)
        from academico.models import Matricula
        transaccional = usa_base_de_datos()
        if Matricula.objects.filter(ciclo=ciclo).exists():
            raise ValidationError('El ciclo ya tiene matrículas. Su calendario no se puede reemplazar desde esta pantalla.')
        if prevision is not None:
            from .tarifas import detalle_calendario
            if detalle_calendario(ciclo, datos, bloquear=True) != prevision:
                raise ValidationError('Las tarifas cambiaron. Revise la vista previa de nuevo.')
        datos = dict(datos, periodo=[str(ciclo.fecha_inicio), str(ciclo.fecha_fin)])
        if transaccional:
            CalendarioFinanciero.objects.update_or_create(ciclo=ciclo, defaults={'datos': datos})
            return
        destino = ruta(ciclo)
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporal = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', dir=destino.parent, delete=False) as archivo:
                temporal = archivo.name
                json.dump(datos, archivo)
                archivo.flush()
                os.fsync(archivo.fileno())
            os.replace(temporal, destino)
        finally:
            if temporal and os.path.exists(temporal):
                os.unlink(temporal)
