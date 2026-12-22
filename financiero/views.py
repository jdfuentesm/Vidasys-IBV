import json
from datetime import date
from urllib.parse import urlencode
from core.auditoria import registrar
from django.core import signing
from core.tiempo import ahora, fecha_local
from django.utils import timezone
from .tarifas import TarifaForm, detalle_calendario, programar, resumen
from .models import Tarifa
from functools import wraps

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.http import HttpResponseForbidden
from django.views.decorators.http import require_http_methods

from academico.models import Estudiante, CicloAcademico, Matricula
from .calendario import guardar, leer, usa_base_de_datos
from .consultas import cuenta
from .forms import CalendarioForm, ConceptoForm, PagoForm
from .models import Pago, ConceptoCobro, ReferenciaConcepto, SolicitudBeca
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
             [[campo.name, str(campo.value())] for campo in form], getattr(form, 'datos_revision', None)]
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
    inicial = {}
    volver = reverse('finanzas_calendario')
    ciclo_id = request.GET.get('ciclo', '')
    if ciclo_id.isascii() and ciclo_id.isdecimal() and len(ciclo_id) < 19:
        volver += '?' + urlencode({'ciclo': ciclo_id})
    if autoriza and request.method == 'GET':
        sugerida = request.GET.get('concepto')
        iniciales = {'MATRICULA': '5.00', 'MENSUALIDAD': '10.00', 'GRADUACION': '50.00'}
        referencia = ReferenciaConcepto.objects.filter(clave=sugerida).first() if sugerida in iniciales else None
        if referencia:
            try:
                fecha = date.fromisoformat(request.GET.get('emision', ''))
            except ValueError:
                fecha = fecha_local()
            inicial = {'concepto': referencia.concepto_id, 'importe': iniciales[sugerida],
                       'vigencia': max(fecha, fecha_local())}
    form = TarifaForm(request.POST if request.method == 'POST' else None, initial=inicial)
    if form.is_valid():
        d = form.cleaned_data
        detalle = f"{d['concepto']} · USD {d['importe']:.2f} desde {d['vigencia']} · {d['motivo']}"
        if revisar(request, form, detalle):
            try:
                programar(request.user, **d)
                messages.success(request, 'Tarifa registrada. Las obligaciones existentes se conservan.')
                return redirect(request.get_full_path())
            except (ValidationError, DatabaseError) as error:
                error_formulario(form, error)
    vigentes = set()
    historial = Tarifa.objects.select_related('concepto', 'responsable').order_by('concepto_id', '-vigencia')
    for tarifa in historial:
        if tarifa.vigencia > fecha_local():
            tarifa.estado = 'Programada'
        elif tarifa.concepto_id in vigentes:
            tarifa.estado = 'Histórica'
        else:
            tarifa.estado = 'Vigente'
            vigentes.add(tarifa.concepto_id)
    return render(request, 'financiero/tarifas.html', {
        'form': form if autoriza else None, 'historial': historial, 'volver': volver})


@financiero()
@require_http_methods(['GET', 'POST'])
def calendario(request):
    configura = request.user.rol in ('DIRECTORA', 'ADMINISTRADOR')
    if request.method == 'POST' and not configura:
        return HttpResponseForbidden()
    seleccion = request.POST.get('ciclo') if request.method == 'POST' else request.GET.get('ciclo')
    inicial = {'ciclo': seleccion}
    ciclo_elegido = None
    if seleccion and seleccion.isascii() and seleccion.isdecimal() and len(seleccion) <= 18:
        ciclo_elegido = CicloAcademico.objects.filter(pk=seleccion).first()
    if ciclo_elegido:
        inicial['anio'] = ciclo_elegido.anio
        inicial['semestre'] = 1 if ciclo_elegido.fecha_inicio.month < 7 else 8
        try:
            guardado = leer(ciclo_elegido)
            if guardado.get('version') == 3:
                inicial['dia_mensual'] = guardado.get('dia_mensual', 15)
        except ValidationError:
            pass
    form = CalendarioForm(request.POST if request.method == 'POST' else None, initial=inicial)
    form.fields['dia_mensual'].disabled = request.user.rol != 'DIRECTORA'
    form.fields['emision'].disabled = request.user.rol != 'DIRECTORA'
    if form.is_valid():
        ciclo = form.cleaned_data['ciclo']
        datos = form.configuracion()
        try:
            if len(form.ciclos) > 1 and not usa_base_de_datos():
                raise ValidationError('Configure un ciclo a la vez cuando el calendario se almacena en archivos.')
            if any(seleccionado.numero_ciclo == 4 for seleccionado in form.ciclos):
                from .graduacion import tarifa_graduacion
                form.ciclo_iv = True
                try:
                    form.graduacion = tarifa_graduacion(ciclo.fecha_fin).importe
                except ValidationError:
                    pass
            form.vista_previa = detalle_calendario(ciclo, datos)
            form.total = sum(fila['importe'] for fila in form.vista_previa)
            fechas = [(c.pk, str(c.fecha_inicio), str(c.fecha_fin), c.anio) for c in form.ciclos]
            detalle = f"{', '.join(map(str, form.ciclos))} · {resumen(ciclo, datos)}"
            form.datos_revision = [str(fechas), str(form.vista_previa)]
            if revisar(request, form, detalle):
                datos.update(responsable=request.user.pk, registro=ahora().isoformat())
                with transaction.atomic():
                    ids = [seleccionado.pk for seleccionado in form.ciclos]
                    bloqueados = list(CicloAcademico.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
                    if [(c.pk, str(c.fecha_inicio), str(c.fecha_fin), c.anio) for c in bloqueados] != fechas:
                        raise ValidationError('Las fechas académicas cambiaron. Revise el calendario nuevamente.')
                    for seleccionado in bloqueados:
                        if request.user.rol != 'DIRECTORA':
                            try:
                                previo = leer(seleccionado)
                            except ValidationError:
                                previo = {}
                            vigente = previo if previo.get('version') == 3 else {}
                            if (
                                vigente.get('dia_mensual', 15) != datos['dia_mensual']
                                or vigente.get('emision', str(seleccionado.fecha_inicio)) != datos['emision']
                            ):
                                raise ValidationError(
                                    'Solo Dirección puede cambiar el día mensual o la emisión de un ciclo.'
                                )
                        guardar(seleccionado, datos, prevision=form.vista_previa)
                        registrar(request.user, 'Finanzas', 'Configurar', 'Calendario', seleccionado.pk,
                                  despues={'fecha_emision': datos['emision']})
                messages.success(request, 'Calendario financiero guardado.')
                return redirect('finanzas_calendario')
        except (ValidationError, OSError, DatabaseError) as error:
            if isinstance(error, ValidationError) and request.user.rol == 'DIRECTORA':
                for clave, campo in (('MATRICULA', 'concepto_matricula'), ('MENSUALIDAD', 'concepto_mensualidad')):
                    if not Tarifa.objects.filter(concepto_id=datos[campo], vigencia__lte=datos['emision']).exists():
                        form.autorizar = reverse('finanzas_tarifas') + '?' + urlencode({
                            'ciclo': ciclo.pk, 'concepto': clave, 'emision': datos['emision'],
                        })
                        break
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
                nombres = {
                    'MATRICULA': ('MATRICULA', 'MATRÍCULA'),
                    'MENSUALIDAD': ('MENSUALIDAD',),
                    'GRADUACION': ('DERECHOS DE GRADUACIÓN', 'DERECHOS DE GRADUACION'),
                }[nombre]
                consulta = Q()
                for variante in nombres:
                    consulta |= Q(nombre__iexact=variante)
                existentes = list(ConceptoCobro.objects.select_for_update().filter(consulta))
                if len(existentes) > 1:
                    raise ValidationError('Hay conceptos duplicados. Administración debe revisar el catálogo.')
                if existentes:
                    concepto = existentes[0]
                    if concepto.estado not in ('ACTIVO', 'ACTIVA'):
                        raise ValidationError('El concepto está inactivo. Administración puede reactivarlo.')
                else:
                    concepto = ConceptoCobro.objects.create(
                        nombre=nombres[0], permite_abonos=form.cleaned_data['abonos'] == 'SI', estado='ACTIVO',
                    )
                vigente, _ = ReferenciaConcepto.objects.get_or_create(clave=nombre, defaults={'concepto': concepto})
                if vigente.concepto_id != concepto.pk:
                    raise ValidationError('Ya hay un concepto institucional vinculado.')
            messages.success(request, 'Concepto de cobro disponible para el calendario.')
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
        prepara_graduacion=request.user.rol == 'DIRECTORA' and estudiante.matriculas.filter(ciclo__numero_ciclo=4).exists(),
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


@financiero()
@require_http_methods(['GET', 'POST'])
def graduacion(request, estudiante_id):
    from .graduacion import emitir, evaluar, tarifa_graduacion
    from .models import DerechoGraduacion

    if request.user.rol != 'DIRECTORA':
        return HttpResponseForbidden()
    estudiante = get_object_or_404(Estudiante, pk=estudiante_id)
    if DerechoGraduacion.objects.filter(estudiante=estudiante).exists():
        messages.info(request, 'Ya se emitieron los derechos de graduación de este expediente.')
        return redirect('finanzas_cuenta', estudiante_id)
    form = forms.Form(request.POST if request.method == 'POST' else None)
    form.fields['matricula'] = forms.ModelChoiceField(
        label='Matrícula de cierre de ciclo IV',
        queryset=Matricula.objects.filter(estudiante=estudiante, ciclo__numero_ciclo=4).order_by('-fecha_matricula'),
        empty_label='Seleccione la matrícula',
    )
    evaluacion = None
    if form.is_valid():
        try:
            hoy = fecha_local()
            tarifa = tarifa_graduacion(hoy)
            matricula = form.cleaned_data['matricula']
            detalle = f'{matricula} · USD {tarifa.importe:.2f} · {hoy:%d/%m/%Y} · Tarifa desde {tarifa.vigencia:%d/%m/%Y}'
            if revisar(request, form, detalle):
                _, creado = emitir(request.user, matricula, tarifa_revisada=tarifa.pk, fecha_revisada=hoy)
                messages.success(request, 'Derechos de graduación emitidos.' if creado else
                                 'Ya se emitieron los derechos de graduación de este expediente.')
                return redirect('finanzas_cuenta', estudiante_id)
            try:
                evaluar(matricula, hoy)
            except ValidationError as error:
                evaluacion = ' '.join(error.messages)
            else:
                evaluacion = 'Cumple los requisitos académicos de graduación.'
        except (ValidationError, DatabaseError) as error:
            error_formulario(form, error)
    return render(request, 'financiero/graduacion.html', {'form': form, 'estudiante': estudiante, 'evaluacion': evaluacion})
