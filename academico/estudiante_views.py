"""Recorrido institucional de estudiantes, con autorización antes de consultar datos."""
from functools import wraps
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import Prefetch, Q
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from core.auditoria import registrar

from .estudiante_forms import EstudianteForm
from .flujo_views import permitido
from .identificacion import reservar_alta
from .trayectoria import Trayectoria
from .models import CicloAcademico, Estudiante, FotoEstudiante, InscripcionCurso, Matricula


def gestion_estudiantes(view):
    @login_required
    @wraps(view)
    def protegida(request, *args, **kwargs):
        if not permitido(request.user, ('SECRETARIA', 'DIRECTORA', 'ADMINISTRADOR')):
            return HttpResponseForbidden('La gestión de estudiantes requiere un rol administrativo autorizado y una cuenta activa.')
        return view(request, *args, **kwargs)
    return protegida


@gestion_estudiantes
@require_http_methods(['GET'])
def estudiantes(request):
    filas = Estudiante.objects.order_by('apellidos', 'nombres', 'pk')
    q = request.GET.get('q', '').strip()[:150]
    estado = request.GET.get('estado', '').strip()[:20]
    ciclo = request.GET.get('ciclo', '')
    for palabra in q.split():
        filas = filas.filter(Q(nombres__icontains=palabra) | Q(apellidos__icontains=palabra) |
                             Q(codigo_estudiante__icontains=palabra))
    if estado:
        filas = filas.filter(estado=estado)
    if ciclo.isdecimal():
        filas = filas.filter(matriculas__ciclo_id=ciclo).distinct()
    else:
        ciclo = ''
    pagina = Paginator(filas, 20).get_page(request.GET.get('page'))
    for estudiante in pagina:
        estudiante.resumen_trayectoria = Trayectoria(estudiante).resumen()
    parametros = request.GET.copy()
    parametros.pop('page', None)
    return render(request, 'academico/estudiantes/listado.html', {
        'pagina': pagina, 'q': q, 'estado': estado, 'ciclo': ciclo,
        'estados': Estudiante.objects.order_by('estado').values_list('estado', flat=True).distinct(),
        'ciclos': CicloAcademico.objects.order_by('-anio', 'numero_ciclo'),
        'parametros': parametros.urlencode(),
    })


@gestion_estudiantes
@require_http_methods(['GET', 'POST'])
def estudiante_formulario(request, estudiante_id=None):
    estudiante = get_object_or_404(Estudiante, pk=estudiante_id) if estudiante_id else None
    form = EstudianteForm(request.POST if request.method == 'POST' else None, request.FILES if request.method == 'POST' else None, instance=estudiante)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                registro = form.save(commit=False)
                if estudiante:
                    registro.save(update_fields=[f for f in form.Meta.fields if f not in ('codigo_estudiante', 'fecha_ingreso')])
                else:
                    clave = form.cleaned_data['solicitud'] or uuid4()
                    solicitud, nueva = reservar_alta(clave, request.user.pk)
                    if not nueva:
                        if solicitud.actor_id != request.user.pk or not solicitud.estudiante_id:
                            raise ValidationError('La solicitud ya se utilizó. Abra un formulario de registro nuevo.')
                        return redirect('estudiante_expediente', estudiante_id=solicitud.estudiante_id)
                    coincidencias = Q()
                    if registro.fecha_nacimiento:
                        coincidencias |= Q(fecha_nacimiento=registro.fecha_nacimiento)
                    if registro.correo:
                        coincidencias |= Q(correo__iexact=registro.correo)
                    if coincidencias and Estudiante.objects.filter(
                        coincidencias, nombres__iexact=registro.nombres, apellidos__iexact=registro.apellidos,
                    ).exists():
                        raise ValidationError('Ya existe un expediente con ese nombre y datos coincidentes. Revíselo antes de registrar otro.')
                    registro.save()
                    solicitud.estudiante = registro
                    solicitud.save(update_fields=['estudiante'])
                if form.cleaned_data.get('retirar_fotografia'):
                    FotoEstudiante.objects.filter(estudiante=registro).delete()
                elif foto := form.cleaned_data.get('fotografia'):
                    FotoEstudiante.objects.update_or_create(estudiante=registro, defaults={'contenido': foto})
                registrar(request.user, 'Académico', 'Actualizar' if estudiante else 'Registrar',
                          'Estudiante', registro.pk, despues={
                              'codigo_estudiante': registro.codigo_estudiante,
                              'fotografia': 'retirada' if form.cleaned_data.get('retirar_fotografia')
                              else 'guardada' if form.cleaned_data.get('fotografia') else 'sin cambio',
                          }, correlacion=None if estudiante else clave)
            messages.success(request, 'Información del estudiante actualizada.' if estudiante else f'Estudiante registrado con código {registro.codigo_estudiante}.')
            return redirect('estudiante_expediente', estudiante_id=registro.pk)
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        except IntegrityError:
            form.add_error(None, 'No se pudo guardar: hay un registro duplicado o datos incompatibles. Revise los datos y vuelva a intentar.')
        except DatabaseError:
            form.add_error(None, 'No se pudo guardar la información. Intente nuevamente; si continúa, contacte a Administración.')
    return render(request, 'academico/estudiantes/formulario.html', {'form': form, 'estudiante': estudiante})


@gestion_estudiantes
@require_http_methods(['GET'])
def estudiante_expediente(request, estudiante_id):
    estudiante = get_object_or_404(Estudiante, pk=estudiante_id)
    inscripciones = InscripcionCurso.objects.select_related('curso__materia', 'curso__ciclo').order_by('curso__materia__nombre')
    matriculas = Matricula.objects.filter(estudiante=estudiante).select_related('ciclo').order_by('-fecha_matricula', '-pk').prefetch_related(
        Prefetch('inscripciones', queryset=inscripciones))
    from financiero.consultas import solvente
    try:
        estado_financiero = {'solvente': solvente(estudiante)}
    except DatabaseError:
        estado_financiero = {'error_cuenta': 'No se pudo consultar la situación financiera. Intente desde el estado de cuenta.'}
    from .antecedentes import promedio_historico_documentado, validados
    historial = validados(estudiante).select_related('materia').order_by('ciclo_original', 'periodo_original', 'pk')
    return render(request, 'academico/estudiantes/expediente.html', {'estudiante': estudiante, 'matriculas': matriculas,
        'estado_financiero': estado_financiero, 'historial': historial,
        'trayectoria': Trayectoria(estudiante).resumen(),
        'promedio_historico': promedio_historico_documentado(estudiante)})


@gestion_estudiantes
@require_http_methods(['GET'])
def estudiante_fotografia(request, estudiante_id):
    foto = get_object_or_404(FotoEstudiante, estudiante_id=estudiante_id)
    respuesta = HttpResponse(bytes(foto.contenido), content_type='image/jpeg')
    respuesta['Cache-Control'] = 'private, no-store'
    respuesta['X-Content-Type-Options'] = 'nosniff'
    return respuesta


@gestion_estudiantes
@require_http_methods(['GET'])
def ficha_matricula(request, matricula_id):
    from decimal import Decimal

    from financiero.models import ReferenciaConcepto

    matricula = get_object_or_404(Matricula.objects.select_related('ciclo', 'estudiante'), pk=matricula_id)
    inscripciones = matricula.inscripciones.select_related('curso__materia', 'curso__maestro').order_by('curso__materia__nombre')
    obligaciones = list(matricula.obligaciones.exclude(estado='ANULADA').select_related('concepto')
                       .order_by('fecha_vencimiento', 'pk'))
    ordinarios = set(ReferenciaConcepto.objects.filter(clave__in=('MATRICULA', 'MENSUALIDAD'))
                    .values_list('concepto_id', flat=True))
    cero = Decimal('0.00')
    for cargo in obligaciones:
        cargo.ordinario = (cargo.concepto_id in ordinarios or
                           cargo.concepto.nombre.upper().replace('Í', 'I').strip() in ('MATRICULA', 'MENSUALIDAD'))
    respuesta = render(request, 'academico/estudiantes/ficha_matricula.html', {
        'matricula': matricula, 'estudiante': matricula.estudiante,
        'trayectoria': Trayectoria(matricula.estudiante).resumen(),
        'inscripciones': inscripciones, 'obligaciones': obligaciones,
        'total_ordinario': sum((cargo.monto_original for cargo in obligaciones if cargo.ordinario), cero),
        'beneficios': sum((cargo.monto_descuento for cargo in obligaciones), cero),
        'total_neto': sum((cargo.monto_final for cargo in obligaciones), cero),
    })
    respuesta['Cache-Control'] = 'private, no-store'
    return respuesta
