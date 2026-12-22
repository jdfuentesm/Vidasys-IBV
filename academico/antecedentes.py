"""Incorporación de resultados documentados sin reconstruir operaciones anteriores."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from core.auditoria import registrar
from core.tiempo import ahora

from .models import AntecedenteAcademico as Antecedente, Estudiante

CAMPOS = (
    'materia', 'ciclo_original', 'periodo_original', 'intento', 'modalidad',
    'nota_final', 'resultado', 'referencia', 'motivo_reconocimiento', 'observaciones',
)


def _autorizar(actor, *roles):
    if not actor.is_authenticated or not actor.is_active or actor.rol not in roles:
        raise PermissionDenied


def _auditar(actor, accion, antecedente, *, antes=None, correlacion=None):
    registrar(actor, 'Académico', accion, 'Antecedente académico', antecedente.pk,
              antes=antes, despues=_resumen(antecedente), correlacion=correlacion)


def _resumen(antecedente):
    return {
        'estado': antecedente.estado, 'revision': antecedente.revision,
        'campos': {
            'materia': antecedente.materia_id, 'ciclo': antecedente.ciclo_original,
            'periodo': antecedente.periodo_original,
            'intento': antecedente.intento, 'modalidad': antecedente.modalidad,
            'resultado': antecedente.resultado,
            'nota_final': str(antecedente.nota_final) if antecedente.nota_final is not None else None,
        },
    }


def _pendiente(actor, estudiante, datos):
    return Antecedente(estudiante=estudiante, registrado_por=actor, registrado_el=ahora(),
                       **{campo: datos[campo] for campo in CAMPOS})


@transaction.atomic
def registrar_antecedente(actor, estudiante, datos):
    _autorizar(actor, 'SECRETARIA')
    estudiante = Estudiante.objects.select_for_update().get(pk=estudiante.pk)
    antecedente = _pendiente(actor, estudiante, datos)
    antecedente.full_clean()
    antecedente.save()
    _auditar(actor, 'Crear', antecedente)
    return antecedente


def _bloquear(antecedente, revision):
    Estudiante.objects.select_for_update().get(pk=antecedente.estudiante_id)
    actual = Antecedente.objects.select_for_update().get(pk=antecedente.pk)
    if actual.revision != revision:
        raise ValidationError('El antecedente cambió. Recargue la ficha y revise la versión vigente.')
    return actual


@transaction.atomic
def corregir(actor, antecedente, revision, datos, *, motivo=''):
    _autorizar(actor, 'SECRETARIA', 'DIRECTORA')
    antecedente = _bloquear(antecedente, revision)
    validado = antecedente.estado == Antecedente.Estado.VALIDADO
    if validado and actor.rol != 'DIRECTORA':
        raise PermissionDenied
    if antecedente.estado == Antecedente.Estado.RECHAZADO:
        raise ValidationError('El antecedente rechazado conserva su resolución.')
    motivo = motivo.strip()
    if validado and not motivo:
        raise ValidationError('Indique el fundamento de la corrección del antecedente validado.')
    antes = _resumen(antecedente)
    for campo in CAMPOS:
        setattr(antecedente, campo, datos[campo])
    antecedente.revision += 1
    if validado:
        antecedente.revisado_por = actor
        antecedente.revisado_el = ahora()
        antecedente.motivo_revision = motivo
    else:
        antecedente.estado = Antecedente.Estado.PENDIENTE
    antecedente.full_clean()
    antecedente.save()
    _auditar(actor, 'Corregir', antecedente, antes=antes)
    return antecedente


@transaction.atomic
def resolver(actor, antecedente, revision, decision, motivo):
    _autorizar(actor, 'DIRECTORA')
    antecedente = _bloquear(antecedente, revision)
    if antecedente.estado != Antecedente.Estado.PENDIENTE:
        raise ValidationError('Solo puede resolver antecedentes pendientes de validación.')
    if decision not in (Antecedente.Estado.VALIDADO, Antecedente.Estado.RECHAZADO, Antecedente.Estado.CORREGIR):
        raise ValidationError('Seleccione una resolución válida.')
    motivo = motivo.strip()
    if not motivo and (decision != Antecedente.Estado.VALIDADO or antecedente.requiere_revision_historica):
        raise ValidationError('Documente el fundamento de la resolución de Dirección.')
    antes = _resumen(antecedente)
    antecedente.estado = decision
    antecedente.revisado_por = actor
    antecedente.revisado_el = ahora()
    antecedente.motivo_revision = motivo
    antecedente.revision += 1
    antecedente.full_clean()
    antecedente.save()
    _auditar(actor, antecedente.get_estado_display(), antecedente, antes=antes)
    return antecedente


def validados(estudiante):
    return Antecedente.objects.filter(estudiante=estudiante, estado=Antecedente.Estado.VALIDADO)


def promedio_historico_documentado(estudiante):
    from django.db.models import Avg

    return validados(estudiante).aggregate(promedio=Avg('nota_final'))['promedio']


def materias_aprobadas(estudiante):
    return set(validados(estudiante).filter(resultado=Antecedente.Resultado.APROBADA)
               .values_list('materia_id', flat=True))


def aprobaciones_hasta(estudiante, fecha):
    from .models import InscripcionCurso

    vigentes = InscripcionCurso.objects.filter(
        matricula__estudiante=estudiante, matricula__estado='ACTIVA', estado='APROBADA',
        curso__estado='FINALIZADO', fecha_cierre__lte=fecha,
    ).values_list('curso__materia_id', flat=True)
    return materias_aprobadas(estudiante) | set(vigentes)


def pendientes_para(estudiante, ciclo, fecha):
    from .trayectoria import Trayectoria

    trayectoria = Trayectoria(estudiante, fecha)
    if trayectoria.configurado:
        from .models import Materia

        return Materia.objects.filter(pk__in=trayectoria.alcance(ciclo.numero_ciclo)).order_by('codigo_materia')
    return pendientes_documentadas(estudiante, ciclo, fecha)


def pendientes_documentadas(estudiante, ciclo, fecha):
    from .models import InscripcionCurso, Materia

    historicas = validados(estudiante).exclude(resultado=Antecedente.Resultado.APROBADA).filter(
        ciclo_original__lt=ciclo.numero_ciclo,
    ).values_list('materia_id', flat=True)
    vigentes = InscripcionCurso.objects.filter(
        matricula__estudiante=estudiante, curso__ciclo__numero_ciclo__lt=ciclo.numero_ciclo,
        curso__estado='FINALIZADO', fecha_cierre__lte=fecha,
    ).exclude(estado='APROBADA').values_list('curso__materia_id', flat=True)
    pendientes = (set(historicas) | set(vigentes)) - aprobaciones_hasta(estudiante, fecha)
    return Materia.objects.filter(pk__in=pendientes).order_by('codigo_materia')


def comprobar_continuidad(estudiante, ciclo, fecha):
    from .models import DecisionContinuidad

    pendientes = set(pendientes_para(estudiante, ciclo, fecha).values_list('pk', flat=True))
    if pendientes:
        decision = DecisionContinuidad.objects.filter(estudiante=estudiante, ciclo_destino=ciclo).first()
        if not decision or not decision.autorizada or not pendientes <= set(decision.materias_pendientes):
            raise ValidationError('Dirección debe autorizar la continuidad hacia este período con las materias pendientes vigentes.')


@transaction.atomic
def decidir_continuidad(actor, estudiante, ciclo, autorizada, motivo, *, revision, materias_revisadas):
    from core.tiempo import fecha_local

    from .models import CicloAcademico, DecisionContinuidad, Matricula

    _autorizar(actor, 'DIRECTORA')
    ciclo = CicloAcademico.objects.select_for_update().get(pk=ciclo.pk)
    estudiante = Estudiante.objects.select_for_update().get(pk=estudiante.pk)
    pendientes = list(pendientes_para(estudiante, ciclo, fecha_local()).values_list('pk', flat=True))
    anterior = DecisionContinuidad.objects.filter(estudiante=estudiante, ciclo_destino=ciclo).first()
    if revision != (anterior.pk if anterior else 0) or set(pendientes) != set(materias_revisadas):
        raise ValidationError('La decisión cambió. Revise la situación vigente.')
    if ciclo.estado != 'ACTIVO' or not pendientes or not motivo.strip():
        raise ValidationError('Seleccione un período activo con materias pendientes e indique el motivo.')
    from .semestres import clave

    if Matricula.objects.filter(estudiante=estudiante, semestre_institucional=clave(ciclo.fecha_inicio),
                                estado='ACTIVA').exists():
        raise ValidationError('La matrícula ya está activa. La decisión de continuidad conserva su historial.')
    decision = DecisionContinuidad.objects.create(
        estudiante=estudiante, ciclo_destino=ciclo, autorizada=autorizada,
        materias_pendientes=pendientes, motivo=motivo.strip(), responsable=actor, fecha=ahora(),
    )
    registrar(actor, 'Académico', 'Autorizar' if autorizada else 'Rechazar', 'Continuidad', decision.pk,
              antes={'estado': 'Autorizada' if anterior.autorizada else 'Rechazada'} if anterior else None,
              despues={'estado': 'Autorizada' if autorizada else 'Rechazada',
                       'campos': {'ciclo': ciclo.pk, 'materias': pendientes}})
    return decision


def avance_por_ciclo(estudiante, fecha):
    from .models import Materia

    aprobadas = aprobaciones_hasta(estudiante, fecha)
    filas = []
    for numero, nombre in Materia.CICLOS_FORMATIVOS:
        catalogo = list(Materia.objects.filter(numero_ciclo_formativo=numero).order_by('codigo_materia'))
        pendientes = [materia for materia in catalogo if materia.pk not in aprobadas]
        filas.append({'ciclo': numero, 'nombre': nombre, 'total': len(catalogo),
                      'aprobadas': len(catalogo) - len(pendientes), 'pendientes': pendientes})
    return filas


@transaction.atomic
def validar_colectivamente(actor, clave, revisiones, fundamento):
    from .models import ValidacionColectiva

    _autorizar(actor, 'DIRECTORA')
    fundamento = fundamento.strip()
    if not revisiones or not fundamento or len(fundamento) > 300 or len(revisiones) > 300:
        raise ValidationError('Revise la selección e indique un fundamento para la autorización colectiva.')
    operacion, nueva = ValidacionColectiva.objects.get_or_create(clave=clave, defaults={
        'responsable': actor, 'cantidad': len(revisiones), 'fundamento': fundamento, 'fecha': ahora(),
    })
    if not nueva:
        if operacion.responsable_id != actor.pk:
            raise PermissionDenied
        return operacion
    estudiantes = Antecedente.objects.filter(pk__in=revisiones).values('estudiante_id')
    list(Estudiante.objects.select_for_update().filter(pk__in=estudiantes).order_by('pk'))
    filas = list(Antecedente.objects.select_for_update().filter(pk__in=revisiones).order_by('pk'))
    if len(filas) != len(revisiones) or any(
        retiro.revision != revisiones[retiro.pk] or retiro.estado != Antecedente.Estado.PENDIENTE
        for retiro in filas
    ):
        raise ValidationError('Al menos un antecedente cambió. Vuelva a revisar el conjunto antes de autorizar.')
    for antecedente in filas:
        if antecedente.requiere_revision_historica:
            raise ValidationError('Los antecedentes con diferencias de regla requieren validación individual.')
        antes = _resumen(antecedente)
        antecedente.estado = Antecedente.Estado.VALIDADO
        antecedente.revision += 1
        antecedente.revisado_por = actor
        antecedente.revisado_el = operacion.fecha
        antecedente.motivo_revision = fundamento
        antecedente.full_clean()
        antecedente.save()
        _auditar(actor, 'Validado', antecedente, antes=antes, correlacion=clave)
    registrar(actor, 'Académico', 'Validar conjunto', 'Validación colectiva', clave,
              despues={'campos': {'cantidad': len(filas)}}, correlacion=clave)
    return operacion
