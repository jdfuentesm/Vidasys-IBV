"""Vistas institucionales para el historial anterior a VidaSYS."""

from django import forms
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from . import antecedentes
from .models import AntecedenteAcademico as Antecedente, CicloAcademico, DecisionContinuidad, Estudiante
from core.tiempo import fecha_local


class DatosAntecedente(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['materia'].empty_label = 'Seleccione la materia'

    class Meta:
        model = Antecedente
        fields = antecedentes.CAMPOS
        labels = {'ciclo_original': 'Ciclo original', 'nota_final': 'Calificación final',
                  'referencia': 'Referencia documental', 'intento': 'Número de intento',
                  'motivo_reconocimiento': 'Motivo del reconocimiento certificado'}
        help_texts = {'periodo_original': 'Use la denominación consignada en el documento de respaldo.',
                      'nota_final': 'Deje en blanco para reconocimiento certificado.'}


class DecisionAntecedente(forms.Form):
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1)
    decision = forms.ChoiceField(choices=Antecedente.Estado.choices[1:], label='Decisión')
    motivo = forms.CharField(max_length=300, required=False)


class CorreccionAntecedente(DatosAntecedente):
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1)
    motivo_revision = forms.CharField(max_length=300, required=False, label='Fundamento de Dirección')


class Continuidad(forms.Form):
    alcance = forms.CharField(widget=forms.HiddenInput)
    decision = forms.TypedChoiceField(choices=(('si', 'Autorizar'), ('no', 'Rechazar')),
                                     coerce=lambda valor: valor == 'si', label='Decisión')
    motivo = forms.CharField(max_length=300)


@login_required
@require_http_methods(['GET'])
def bandeja(request):
    antecedentes._autorizar(request.user, 'SECRETARIA', 'DIRECTORA', 'ADMINISTRADOR')
    q = request.GET.get('q', '').strip()[:100]
    estudiantes = Estudiante.objects.order_by('apellidos', 'nombres', 'pk')
    if q:
        estudiantes = estudiantes.filter(Q(codigo_estudiante__icontains=q) |
                                         Q(nombres__icontains=q) | Q(apellidos__icontains=q))
    pendientes = Antecedente.objects.filter(estado=Antecedente.Estado.PENDIENTE).select_related(
        'estudiante', 'materia').order_by('pk')[:30]
    from financiero.models import SaldoInicial

    saldos = SaldoInicial.objects.filter(estado=SaldoInicial.Estado.PENDIENTE).select_related(
        'estudiante').order_by('pk')[:30]
    return render(request, 'academico/antecedentes/bandeja.html', {
        'q': q, 'estudiantes': estudiantes[:30], 'pendientes': pendientes, 'saldos_pendientes': saldos,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def ficha(request, estudiante_id):
    antecedentes._autorizar(request.user, 'SECRETARIA', 'DIRECTORA', 'ADMINISTRADOR')
    estudiante = get_object_or_404(Estudiante, pk=estudiante_id)
    formulario = None
    if request.user.rol == 'SECRETARIA':
        formulario = DatosAntecedente(request.POST if request.method == 'POST' else None)
        if formulario.is_valid():
            try:
                antecedentes.registrar_antecedente(request.user, estudiante, formulario.cleaned_data)
            except ValidationError as error:
                formulario.add_error(None, ' '.join(error.messages))
            else:
                return redirect('antecedentes_ficha', estudiante_id=estudiante.pk)
    elif request.method == 'POST':
        raise PermissionDenied
    ciclos = CicloAcademico.objects.filter(estado='ACTIVO', numero_ciclo__gt=1).order_by('fecha_inicio')
    return render(request, 'academico/antecedentes/ficha.html', {
        'estudiante': estudiante, 'formulario': formulario, 'ciclos': ciclos,
        'promedio_historico': antecedentes.promedio_historico_documentado(estudiante),
        'historial': estudiante.antecedentes.select_related('materia').order_by('ciclo_original', 'periodo_original', 'pk'),
        'decisiones': DecisionContinuidad.objects.filter(estudiante=estudiante).select_related('ciclo_destino'),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def detalle(request, antecedente_id):
    antecedentes._autorizar(request.user, 'SECRETARIA', 'DIRECTORA', 'ADMINISTRADOR')
    registro = get_object_or_404(Antecedente.objects.select_related('estudiante', 'materia'), pk=antecedente_id)
    direccion = request.user.rol == 'DIRECTORA'
    editable = ((request.user.rol == 'SECRETARIA' and registro.estado in ('PENDIENTE', 'CORREGIR'))
                or (direccion and registro.estado == 'VALIDADO'))
    revisable = direccion and registro.estado == 'PENDIENTE'
    datos = request.POST if request.method == 'POST' else None
    if editable:
        formulario = CorreccionAntecedente(datos, instance=registro, initial={'revision': registro.revision})
    elif revisable:
        formulario = DecisionAntecedente(datos, initial={'revision': registro.revision})
    else:
        formulario = None
    if request.method == 'POST':
        if formulario is None:
            raise PermissionDenied
        if formulario.is_valid():
            campos = formulario.cleaned_data
            try:
                if revisable:
                    antecedentes.resolver(request.user, registro, campos['revision'], campos['decision'], campos['motivo'])
                else:
                    antecedentes.corregir(request.user, registro, campos['revision'], campos, motivo=campos['motivo_revision'])
            except ValidationError as error:
                formulario.add_error(None, ' '.join(error.messages))
            else:
                return redirect('antecedentes_detalle', antecedente_id=registro.pk)
            registro.refresh_from_db()
    return render(request, 'academico/antecedentes/detalle.html', {
        'registro': registro, 'formulario': formulario, 'revisable': revisable,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def continuidad(request, estudiante_id, ciclo_id):
    antecedentes._autorizar(request.user, 'DIRECTORA')
    estudiante = get_object_or_404(Estudiante, pk=estudiante_id)
    ciclo = get_object_or_404(CicloAcademico, pk=ciclo_id)
    pendientes = antecedentes.pendientes_para(estudiante, ciclo, fecha_local())
    ultima = DecisionContinuidad.objects.filter(estudiante=estudiante, ciclo_destino=ciclo).first()
    identidad = [request.user.pk, estudiante.pk, ciclo.pk]
    salt = 'continuidad-academica'
    alcance = signing.dumps([identidad, ultima.pk if ultima else 0,
                             list(pendientes.values_list('pk', flat=True))], salt=salt)
    formulario = Continuidad(request.POST if request.method == 'POST' else None,
                             initial={'alcance': alcance})
    if formulario.is_valid():
        datos = formulario.cleaned_data
        try:
            revisados, revision, materias = signing.loads(datos['alcance'], salt=salt, max_age=7200)
            if revisados != identidad:
                raise signing.BadSignature
            antecedentes.decidir_continuidad(request.user, estudiante, ciclo, datos['decision'], datos['motivo'],
                                             revision=revision, materias_revisadas=materias)
        except signing.BadSignature:
            formulario.add_error(None, 'La revisión no está vigente. Recargue los datos de continuidad.')
        except ValidationError as error:
            formulario.add_error(None, ' '.join(error.messages))
        else:
            return redirect('antecedentes_ficha', estudiante_id=estudiante.pk)
    return render(request, 'academico/antecedentes/continuidad.html', {
        'estudiante': estudiante, 'ciclo': ciclo, 'pendientes': pendientes, 'formulario': formulario,
    })


class CargaExcel(forms.Form):
    archivo = forms.FileField(label='Plantilla Excel completada')


@login_required
@require_http_methods(['GET'])
def plantilla_excel(request):
    from django.http import HttpResponse
    from .antecedentes_excel import plantilla

    antecedentes._autorizar(request.user, 'ADMINISTRADOR')
    return HttpResponse(plantilla(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': 'attachment; filename="antecedentes-institucionales.xlsx"'})


@login_required
@require_http_methods(['GET', 'POST'])
def importar(request, lote_id=None):
    from . import antecedentes_excel
    from .models import LoteAntecedentes, Materia

    antecedentes._autorizar(request.user, 'ADMINISTRADOR')
    lote = get_object_or_404(LoteAntecedentes, pk=lote_id) if lote_id else None
    formulario = CargaExcel(request.POST if request.method == 'POST' and lote is None else None, request.FILES)
    error = None
    if request.method == 'POST':
        if lote is not None:
            try:
                antecedentes_excel.confirmar(request.user, lote)
            except ValidationError as excepcion:
                error = ' '.join(excepcion.messages)
            else:
                return redirect('antecedentes_lote', lote_id=lote.pk)
        elif formulario.is_valid():
            try:
                lote = antecedentes_excel.preparar(request.user, formulario.cleaned_data['archivo'])
            except ValidationError as excepcion:
                formulario.add_error('archivo', excepcion)
            else:
                return redirect('antecedentes_lote', lote_id=lote.pk)
    vista = []
    if lote and lote.filas:
        estudiantes = Estudiante.objects.in_bulk({fila['estudiante'] for fila in lote.filas})
        materias = Materia.objects.in_bulk({fila['materia'] for fila in lote.filas})
        vista = [dict(fila, estudiante=estudiantes.get(fila['estudiante']), materia=materias.get(fila['materia']))
                 for fila in lote.filas]
    return render(request, 'academico/antecedentes/importar.html', {
        'formulario': formulario, 'lote': lote, 'vista': vista, 'error': error,
    })
