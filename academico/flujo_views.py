from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from .docencia import puede_ejercer
from .flujo import (autorizar_extra, cerrar_curso, firma_calendario, guardar_calendario,
                    matricular, propuesta, requisitos_cierre, firma_cierre, resumen_docente, actualizar_sesion)
from .flujo_forms import (ExtraordinariaDireccionForm, MatriculaSecretariaForm,
                          PropuestaCalendarioForm, SesionPropuestaForm, GestionSesionForm)
from .models import Curso, Estudiante, SesionClase


def permitido(usuario, roles):
    return usuario.is_active and usuario.rol in roles


def mostrar_error(form, error):
    if isinstance(error, ValidationError):
        form.add_error(None, ' '.join(error.messages))
    else:
        form.add_error(None, 'No se pudo guardar. Revise la configuración o recargue la página; no se guardó parcialmente.')


@login_required
def matricula_secretaria(request, estudiante_id=None):
    from core.tiempo import fecha_local

    from .models import CicloAcademico, Matricula
    from .presentacion_operativa import ciclos_para_matricula
    from .semestres import clave
    from .trayectoria import Trayectoria

    if not permitido(request.user, ('SECRETARIA', 'DIRECTORA', 'ADMINISTRADOR')):
        return HttpResponseForbidden('La matrícula requiere Secretaría o un rol administrativo autorizado.')

    hoy = fecha_local()
    ciclos = list(CicloAcademico.objects.filter(estado='ACTIVO').order_by('fecha_inicio', 'numero_ciclo'))
    periodos = sorted({clave(c.fecha_inicio) for c in ciclos} | {clave(hoy)})
    periodo = request.GET.get('semestre', clave(hoy))
    if periodo not in periodos:
        periodo = clave(hoy)
    seleccion = estudiante_id or request.GET.get('estudiante')
    estudiante = None
    if seleccion:
        if not str(seleccion).isascii() or not str(seleccion).isdecimal() or len(str(seleccion)) > 18:
            return HttpResponseForbidden('Seleccione un expediente válido.')
        estudiante = get_object_or_404(Estudiante, pk=seleccion)

    form = MatriculaSecretariaForm(request.POST if request.method == 'POST' else None,
                                  initial={'fecha_matricula': hoy.isoformat()})
    if estudiante:
        form.fields['estudiante'].queryset = Estudiante.objects.filter(pk=estudiante.pk)
        form.fields['estudiante'].initial = estudiante.pk
        form.fields['estudiante'].disabled = True
    confirmacion = None
    if request.method == 'POST' and form.is_valid():
        estudiante = form.cleaned_data['estudiante']
        periodo = clave(form.cleaned_data['ciclo'].fecha_inicio)
        try:
            matricula, inscripciones, creada = matricular(actor=request.user, **form.cleaned_data)
            confirmacion = {'matricula': matricula, 'inscripciones': inscripciones}
            messages.success(request, 'Matrícula registrada con las materias que corresponden al estudiante.' if creada
                             else 'Matrícula existente verificada. Se conservaron sus registros y cierres.')
        except (ValidationError, DatabaseError) as error:
            mostrar_error(form, error)
    activas = Matricula.objects.filter(estado='ACTIVA', semestre_institucional=periodo)
    existentes = activas.filter(estudiante=estudiante).select_related('ciclo').first() if estudiante else None
    selector = Estudiante.objects.filter(estado='ACTIVO').exclude(pk__in=activas.values('estudiante_id'))
    selector = selector.order_by('apellidos', 'nombres', 'pk')
    momento = form.cleaned_data.get('fecha_matricula', hoy) if hasattr(form, 'cleaned_data') else hoy
    trayectoria = Trayectoria(estudiante, momento) if estudiante else None
    avisos = []
    elegibles = []
    if trayectoria and not existentes:
        for ciclo in ciclos:
            if clave(ciclo.fecha_inicio) != periodo:
                continue
            error = trayectoria.error(ciclo)
            if not error and hasattr(ciclo, 'plan') and ciclo.plan.confirmado:
                elegibles.append(ciclo.pk)
            else:
                avisos.append((ciclo, error or 'No hay programación académica confirmada.'))
    if request.method != 'POST':
        form.fields['ciclo'].queryset = form.fields['ciclo'].queryset.filter(pk__in=elegibles)
    vista = []
    error_vista = ''
    if not existentes and elegibles:
        form.fields['ciclo'].queryset = form.fields['ciclo'].queryset.filter(pk__in=elegibles)
        try:
            vista = ciclos_para_matricula(form)
            for oferta in vista:
                oferta['omitidas'] = [c for c in oferta['cursos'] if c.materia_id in trayectoria.aprobadas]
                oferta['cursos'] = [c for c in oferta['cursos'] if c.materia_id not in trayectoria.aprobadas]
        except DatabaseError:
            error_vista = 'No se pudo consultar la vista previa de la oferta. Recargue antes de confirmar.'
    return render(request, 'academico/matricula_secretaria.html', {
        'form': form, 'confirmacion': confirmacion, 'estudiante': estudiante, 'selector': selector,
        'matricula_existente': existentes, 'registro': existentes or (confirmacion['matricula'] if confirmacion else None),
        'trayectoria': trayectoria.resumen() if trayectoria else None,
        'periodo': periodo, 'periodos': periodos, 'avisos': avisos, 'vista_ciclos': vista, 'error_vista': error_vista,
    })


@login_required
def mis_cursos(request):
    if not puede_ejercer(request.user):
        return HttpResponseForbidden('Esta pantalla corresponde a docentes activos.')
    cursos = Curso.objects.filter(maestro__usuario=request.user, maestro__estado="ACTIVO").select_related('materia','ciclo')
    return render(request,'academico/mis_cursos.html',{'cursos':cursos, 'resumenes': [resumen_docente(c) for c in cursos]})


@login_required
def programar_sesiones(request, curso_id):
    if not puede_ejercer(request.user):
        return HttpResponseForbidden('Solo el docente del curso puede proponer su calendario.')
    curso = get_object_or_404(Curso.objects.filter(maestro__usuario=request.user, maestro__estado="ACTIVO"), pk=curso_id)
    sesiones = list(SesionClase.objects.filter(curso=curso).order_by('numero_clase'))
    revision = firma_calendario(curso,sesiones)
    configuracion = PropuestaCalendarioForm(request.POST if request.POST.get('accion') == 'proponer' else None)
    filas = []
    error_general = ''
    if request.method == 'POST' and curso.estado not in ('FINALIZADO','CANCELADO'):
        iniciales = []
        if request.POST.get('accion') == 'proponer' and configuracion.is_valid():
            d = configuracion.cleaned_data
            try:
                iniciales = propuesta(d['fecha_inicial'],d['frecuencia'],d['hora_inicio'],d['duracion_minutos'],d['intervalo_dias'])
            except (ValidationError, OverflowError) as error:
                mostrar_error(configuracion, error if isinstance(error,ValidationError) else ValidationError('Las fechas o duración exceden el intervalo admitido.'))
        elif request.POST.get('accion') == 'guardar':
            iniciales = [{'numero_clase': n} for n in range(1,7)]
        existentes = {s.numero_clase:s for s in sesiones}
        for inicial in iniciales:
            numero = inicial['numero_clase']
            if numero in existentes:
                inicial = {f:getattr(existentes[numero],f) for f in ('numero_clase','fecha','hora_inicio','hora_fin')}
            filas.append(SesionPropuestaForm(
                request.POST if request.POST.get('accion') == 'guardar' else None,
                initial=inicial, numero=numero, existente=numero in existentes, prefix=f'clase-{numero}'))
        if request.POST.get('accion') == 'guardar':
            validas = [f.is_valid() for f in filas]
            if len(filas) == 6 and all(validas):
                try:
                    cantidad = guardar_calendario(curso.pk,request.user,[f.cleaned_data for f in filas],request.POST.get('revision',''))
                    messages.success(request,f'Calendario confirmado: {cantidad} sesiones ordinarias creadas. Las existentes se conservaron.')
                    return redirect('programar_sesiones',curso_id=curso.pk)
                except (ValidationError,DatabaseError) as error:
                    error_general = ' '.join(error.messages) if isinstance(error,ValidationError) else 'No se pudo guardar el calendario; no se guardó parcialmente.'
    return render(request,'academico/programar_sesiones.html',{'curso':curso,'sesiones':sesiones,
        'configuracion':configuracion,'filas':filas,'revision':request.POST.get('revision',revision) if request.POST.get('accion')=='guardar' else revision,
        'error_general':error_general})


@login_required
def cierre_curso(request, curso_id):
    if not puede_ejercer(request.user):
        return HttpResponseForbidden('Solo el docente del curso puede solicitar su cierre.')
    curso = get_object_or_404(Curso.objects.filter(maestro__usuario=request.user, maestro__estado="ACTIVO"),pk=curso_id)
    sesiones = list(SesionClase.objects.filter(curso=curso).order_by('numero_clase'))
    revision = firma_cierre(curso,sesiones)
    if request.method == 'POST':
        try:
            cerrar_curso(curso.pk,request.user,request.POST.get('revision',''))
            messages.success(request,'Cierre académico completado. Se fijaron los resultados definitivos; las reprobaciones por inasistencia se conservaron.')
            return redirect('cierre_curso',curso_id=curso.pk)
        except (ValidationError,DatabaseError) as error:
            messages.error(request,' '.join(error.messages) if isinstance(error,ValidationError) else 'No se pudo finalizar; recargue y revise el curso.')
    errores = requisitos_cierre(curso)
    if curso.estado == 'CANCELADO': errores.append('El curso está cancelado y no puede finalizarse desde aquí.')
    return render(request,'academico/cierre_curso.html',{'curso':curso,'sesiones':sesiones,'errores':errores,'revision':revision, 'resumen': resumen_docente(curso)})


@login_required
def autorizar_clase_extraordinaria(request):
    if not permitido(request.user, ('DIRECTORA',)):
        return HttpResponseForbidden('Solo una usuaria autenticada, activa y con rol DIRECTORA puede autorizar extraordinarias.')
    form = ExtraordinariaDireccionForm(request.POST or None, usuario=request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            autorizar_extra(form.save(commit=False),request.user)
            messages.success(request,'Clase extraordinaria autorizada por Dirección y registrada correctamente.')
            return redirect('autorizar_clase_extraordinaria')
        except (ValidationError,DatabaseError) as error:
            mostrar_error(form,error)
    return render(request,'academico/autorizar_clase.html',{'form':form})


@login_required
def gestionar_sesion(request, curso_id, sesion_id):
    if not puede_ejercer(request.user):
        return HttpResponseForbidden('Solo el docente del curso puede gestionar sesiones.')
    curso = get_object_or_404(Curso.objects.filter(maestro__usuario=request.user, maestro__estado="ACTIVO"), pk=curso_id)
    sesion = get_object_or_404(SesionClase, pk=sesion_id, curso=curso)
    revision = firma_calendario(curso, list(SesionClase.objects.filter(curso=curso).order_by('numero_clase')))
    form = GestionSesionForm(request.POST if request.method == 'POST' else None, instance=sesion, initial={'revision': revision})
    editable = curso.estado == 'ACTIVO' and sesion.estado in ('PROGRAMADA', 'SUSPENDIDA')
    if request.method == 'POST':
        if not editable:
            return HttpResponseForbidden('Sesión solo para consulta. Solicite revisión de Dirección.')
        if form.is_valid():
            try:
                actualizar_sesion(curso.pk, sesion.pk, request.user, form.cleaned_data, form.cleaned_data['revision'])
                messages.success(request, 'Sesión actualizada. Puede continuar con la asistencia o revisar el cierre.')
                return redirect('programar_sesiones', curso_id=curso.pk)
            except (ValidationError, DatabaseError) as error:
                mostrar_error(form, error)
    from .solicitudes import bloqueo_cancelacion
    bloqueo = bloqueo_cancelacion(curso, sesion)
    return render(request, 'academico/gestionar_sesion.html', {'curso': curso, 'sesion': sesion, 'form': form, 'editable': editable, 'bloqueo_cancelacion': bloqueo})
