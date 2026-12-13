import json
from django.core import signing
from django.utils import timezone
from .tarifas import TarifaForm, programar, resumen
from .models import Tarifa
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.http import HttpResponseForbidden
from django.views.decorators.http import require_http_methods

from academico.models import Estudiante, CicloAcademico
from .calendario import guardar, leer
from .consultas import cuenta
from .forms import CalendarioForm, ConceptoForm, PagoForm
from .models import Pago, ConceptoCobro, SolicitudBeca
from .servicios import puede_cobrar, reservar_recibo, registrar_pago


def financiero(escritura=False):
    def decorar(view):
        @login_required
        @wraps(view)
        def protegida(request, *args, **kwargs):
            if not request.user.is_active or request.user.rol not in ('SECRETARIA', 'ADMINISTRADOR', 'DIRECTORA'):
                return HttpResponseForbidden('Su cuenta no tiene acceso financiero.')
            if escritura and not puede_cobrar(request.user):
                return HttpResponseForbidden('Dirección tiene acceso financiero de consulta únicamente.')
            return view(request, *args, **kwargs)
        return protegida
    return decorar


def error_formulario(form, error):
    form.add_error(None, ' '.join(error.messages) if isinstance(error, ValidationError) else
                   'La operación no se completó. Revise la configuración y el historial antes de volver a intentar.')


@financiero()
@require_http_methods(['GET'])
def panel(request):
    q = request.GET.get('q', '').strip()[:150]
    estudiantes = Estudiante.objects.order_by('apellidos', 'nombres', 'pk')
    for palabra in q.split():
        estudiantes = estudiantes.filter(Q(nombres__icontains=palabra) | Q(apellidos__icontains=palabra) | Q(codigo_estudiante__icontains=palabra))
    ciclos = listado_calendarios()
    return render(request, 'financiero/panel.html', {'pagina': Paginator(estudiantes, 20).get_page(request.GET.get('page')), 'q': q,
        'ciclos': ciclos, 'puede_cobrar': puede_cobrar(request.user)})


def listado_calendarios():
    ciclos = []
    for ciclo in CicloAcademico.objects.order_by('-anio', 'numero_ciclo'):
        try:
            datos = leer(ciclo)
            detalle = (f"Emisión {datos['emision']} · Matrícula {datos['matricula']} · "
                       + ', '.join(datos['meses']) + ' · ')
            try:
                detalle += resumen(ciclo, datos)
            except ValidationError as error:
                detalle += ' '.join(error.messages)
        except ValidationError as error:
            detalle = 'Pendiente · ' + ' '.join(error.messages)
        ciclos.append((ciclo, detalle))
    return ciclos


def revisar(request, form, detalle):
    # Confirmar solo los mismos valores revisados por la misma cuenta.
    datos = [request.user.pk, request.path, detalle,
             [[campo.name, str(campo.value())] for campo in form]]
    firma = request.POST.get('firma')
    if firma:
        try:
            if signing.loads(firma, max_age=900) == datos:
                return True
        except signing.BadSignature:
            pass
        form.add_error(None, 'Revisión caducada o modificada. Confirme los datos actuales.')
    form.firma = signing.dumps(datos)
    form.detalle = detalle
    return False


@financiero()
@require_http_methods(['GET', 'POST'])
def tarifas(request):
    autoriza = request.user.rol == 'DIRECTORA'
    if request.method == 'POST' and not autoriza:
        return HttpResponseForbidden()
    form = TarifaForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        d = form.cleaned_data
        detalle = f"{d['concepto']} · USD {d['importe']:.2f} desde {d['vigencia']} · {d['motivo']}"
        if revisar(request, form, detalle):
            try:
                programar(request.user, **d)
                messages.success(request, 'Tarifa registrada. Las obligaciones existentes se conservan.')
                return redirect('finanzas_tarifas')
            except (ValidationError, DatabaseError) as error:
                error_formulario(form, error)
    vigentes = set()
    historial = Tarifa.objects.select_related('concepto', 'responsable').order_by('concepto_id', '-vigencia')
    for tarifa in historial:
        if tarifa.vigencia > timezone.localdate():
            tarifa.estado = 'Programada'
        elif tarifa.concepto_id in vigentes:
            tarifa.estado = 'Histórica'
        else:
            tarifa.estado = 'Vigente'
            vigentes.add(tarifa.concepto_id)
    return render(request, 'financiero/tarifas.html', {
        'form': form if autoriza else None, 'historial': historial})


@financiero()
@require_http_methods(['GET', 'POST'])
def calendario(request):
    configura = request.user.rol in ('DIRECTORA', 'ADMINISTRADOR')
    if request.method == 'POST' and not configura:
        return HttpResponseForbidden()
    form = CalendarioForm(request.POST if request.method == 'POST' else None,
                          initial={'ciclo': request.GET.get('ciclo')})
    if form.is_valid():
        ciclo = form.cleaned_data['ciclo']
        datos = form.configuracion()
        try:
            try:
                detalle = resumen(ciclo, datos)
            except ValidationError as error:
                detalle = ' '.join(error.messages)
            detalle = (f"{ciclo} · Emisión {datos['emision']} · Vence matrícula {datos['matricula']} · "
                       f"Meses {', '.join(datos['meses'])} · {detalle}")
            if revisar(request, form, detalle):
                datos.update(responsable=request.user.pk, registro=timezone.now().isoformat())
                guardar(ciclo, datos)
                messages.success(request, 'Calendario financiero guardado.')
                return redirect('finanzas_calendario')
        except (ValidationError, OSError, DatabaseError) as error:
            error_formulario(form, error)
    return render(request, 'financiero/calendario.html', {
        'form': form if configura else None, 'conceptos': ConceptoForm(), 'ciclos': listado_calendarios()})


@financiero()
@require_http_methods(['POST'])
def concepto(request):
    if request.user.rol not in ('DIRECTORA', 'ADMINISTRADOR'):
        return HttpResponseForbidden()
    form = ConceptoForm(request.POST)
    if form.is_valid():
        try:
            with transaction.atomic():
                nombre = form.cleaned_data['nombre']
                # No sustituye catálogos ni cambia la política de un concepto previo.
                if ConceptoCobro.objects.filter(nombre__iexact=nombre).exists() or (nombre == 'MATRICULA' and ConceptoCobro.objects.filter(nombre__iexact='MATRÍCULA').exists()):
                    raise ValidationError('El concepto ya existe. Se conservó su configuración de abonos.')
                ConceptoCobro.objects.create(nombre=nombre, permite_abonos=form.cleaned_data['abonos'] == 'SI', estado='ACTIVO')
            messages.success(request, 'Concepto creado con la política de abonos seleccionada.')
            return redirect('finanzas_calendario')
        except (ValidationError, DatabaseError) as error:
            error_formulario(form, error)
    return render(request, 'financiero/calendario.html', {'form': CalendarioForm(), 'conceptos': form, 'ciclos': listado_calendarios()})


@financiero()
@require_http_methods(['GET'])
def estado_cuenta(request, estudiante_id):
    estudiante = get_object_or_404(Estudiante, pk=estudiante_id)
    try:
        datos = cuenta(estudiante)
    except DatabaseError:
        datos = {'error_cuenta': 'No se pudo consultar el estado de cuenta. Contacte a Administración; la solvencia no se puede determinar en este momento.'}
    pagos = Pago.objects.filter(estudiante=estudiante).prefetch_related('detalles__obligacion__concepto').order_by('-fecha_pago', '-pk')
    return render(request, 'financiero/cuenta.html', dict(datos, estudiante=estudiante,
        pagos=pagos, puede_cobrar=puede_cobrar(request.user),
        solicitudes_beca=SolicitudBeca.objects.filter(matricula__estudiante=estudiante).select_related('matricula__ciclo','directora')))


@financiero(escritura=True)
@require_http_methods(['GET', 'POST'])
def pago_nuevo(request, estudiante_id):
    estudiante = get_object_or_404(Estudiante, pk=estudiante_id)
    try:
        datos = cuenta(estudiante)
        token = reservar_recibo(request.user, estudiante) if request.method == 'GET' else request.POST.get('token', '')
    except (DatabaseError, ValidationError) as error:
        return render(request, 'financiero/pago.html', {'estudiante': estudiante,
            'error_pago': 'No se puede abrir el cobro. Contacte a Administración y compruebe el historial antes de volver a intentar.'}, status=503)
    # El formulario conserva importes enviados para reconocer reenvíos sin alterar el saldo mostrado.
    form = PagoForm(request.POST if request.method == 'POST' else None, filas=datos['filas'], initial={'token': token})
    if request.method == 'POST' and form.is_valid():
        try:
            pago, creado = registrar_pago(usuario=request.user, estudiante=estudiante, token=form.cleaned_data['token'],
                metodo=form.cleaned_data['metodo'], referencia=form.cleaned_data['referencia'], aplicaciones=form.aplicaciones())
            messages.success(request, 'Pago registrado correctamente.' if creado else 'Este pago ya fue registrado. Se muestra el mismo recibo sin duplicarlo.')
            return redirect('finanzas_recibo', pago_id=pago.pk)
        except (ValidationError, DatabaseError) as error:
            error_formulario(form, error)
    from .presentacion_operativa import preparar_cobro
    try:
        presentacion = preparar_cobro(form, datos, request.user)
    except DatabaseError:
        return render(request, 'financiero/pago.html', {'estudiante': estudiante,
            'error_pago': 'No se pudo consultar caja y obligaciones. No confirme un cobro con información incompleta.'}, status=503)
    return render(request, 'financiero/pago.html', dict(form=form, estudiante=estudiante, **presentacion))


@financiero()
@require_http_methods(['GET'])
def recibo(request, pago_id):
    pago = get_object_or_404(Pago.objects.select_related('estudiante', 'usuario').prefetch_related('detalles__obligacion__concepto', 'detalles__obligacion__matricula'), pk=pago_id)
    return presentar_recibo(request, pago)


def presentar_recibo(request, pago, *, portal=False):
    """Presentación compartida; cada endpoint debe resolver antes un pago autorizado."""
    snapshot = None
    if (pago.observaciones or '').startswith('VIDASYS_RECIBO_V1\n'):
        try:
            snapshot = json.loads(pago.observaciones.split('\n', 1)[1])
        except (ValueError, IndexError):
            pass
    return render(request, 'financiero/recibo.html', {'pago': pago, 'snapshot': snapshot, 'portal': portal,
        'anulacion': pago.solicitudes_anulacion.filter(estado='APROBADA').select_related('directora').first()})
