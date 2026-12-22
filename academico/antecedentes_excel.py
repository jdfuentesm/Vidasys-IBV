"""Plantilla y lectura acotada de antecedentes Excel."""

import hashlib
import io
import json
import re
from decimal import Decimal, InvalidOperation
from zipfile import BadZipFile, ZipFile

from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException
from django.core.exceptions import ValidationError
from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from xml.etree.ElementTree import ParseError

from core.auditoria import registrar
from core.tiempo import ahora

from .antecedentes import _auditar, _autorizar, _pendiente
from .models import AntecedenteAcademico as Antecedente, Estudiante, LoteAntecedentes, Materia

COLUMNAS = (
    'Código de estudiante', 'Código de materia', 'Ciclo original', 'Período original', 'Intento',
    'Modalidad', 'Calificación final', 'Resultado', 'Referencia documental',
    'Motivo del reconocimiento', 'Observaciones',
)
MAX_FILAS = 300
MAX_ARCHIVO = 1024 * 1024


def plantilla():
    libro = Workbook()
    instrucciones = libro.active
    instrucciones.title = 'Instrucciones'
    for linea in (
        'Complete solamente la hoja Antecedentes. Conserve su encabezado.',
        'Use códigos de estudiante y materia ya registrados; no use nombres como identificadores.',
        'Use ciclos del 1 al 4 y la denominación del período de su respaldo documental.',
        'Indique 1 como intento inicial e incremente el número si hubo un intento adicional en el mismo período.',
        'Modalidades: DETALLADO (nota real) y RECONOCIDO (sin nota; motivo obligatorio).',
        'Resultados: APROBADA, REPROBADA_ACADEMICAMENTE, REPROBADA_POR_INASISTENCIA y PENDIENTE.',
        'El reconocimiento certificado solo admite APROBADA. Indique referencia documental en toda fila.',
        'Use valores simples sin fórmulas. Se admiten 300 filas por archivo.',
        'La confirmación crea antecedentes pendientes. Dirección examina el respaldo y valida cada resultado.',
    ):
        instrucciones.append([linea])
    instrucciones.column_dimensions['A'].width = 105
    hoja = libro.create_sheet('Antecedentes')
    hoja.append(COLUMNAS)
    hoja.freeze_panes = 'A2'
    for celda in hoja[1]:
        hoja.column_dimensions[celda.column_letter].width = max(15, len(celda.value) + 4)
    datos = io.BytesIO()
    libro.save(datos)
    return datos.getvalue()


def _validar_contenedor(datos):
    with ZipFile(io.BytesIO(datos)) as zip_excel:
        archivos = zip_excel.infolist()
        if len(archivos) > 60 or len({item.filename for item in archivos}) != len(archivos):
            raise ValidationError('El archivo contiene demasiadas partes o partes repetidas.')
        if sum(item.file_size for item in archivos) > 5 * MAX_ARCHIVO:
            raise ValidationError('El contenido de Excel supera el tamaño permitido.')
        for archivo in archivos:
            nombre = archivo.filename.lower()
            if nombre.endswith(('.xml', '.rels')):
                raiz = fromstring(zip_excel.read(archivo))
                if any(n.tag.rsplit('}', 1)[-1] == 'f' for n in raiz.iter()):
                    raise ValidationError('La plantilla solo admite valores, sin fórmulas.')
                if nombre.endswith('.rels') and any(n.get('TargetMode') == 'External' for n in raiz):
                    raise ValidationError('La plantilla solo admite datos locales al archivo.')
                if nombre.startswith('xl/worksheets/') and nombre.endswith('.xml'):
                    for nodo in raiz.iter():
                        etiqueta = nodo.tag.rsplit('}', 1)[-1]
                        coordenada = nodo.get('r', '')
                        if etiqueta == 'row' and (not re.fullmatch(r'[1-9][0-9]{0,2}', coordenada)
                                                   or int(coordenada) > MAX_FILAS + 1):
                            raise ValidationError('La plantilla supera el límite de filas.')
                        if etiqueta == 'c' and not re.fullmatch(r'[A-K][1-9][0-9]{0,2}', coordenada):
                            raise ValidationError('Hay datos fuera de las columnas de la plantilla.')
            elif not archivo.is_dir():
                raise ValidationError('La plantilla contiene un tipo de archivo no permitido.')


def extraer(archivo):
    datos = archivo.read(MAX_ARCHIVO + 1)
    if len(datos) > MAX_ARCHIVO:
        raise ValidationError('El archivo supera 1 MiB.')
    try:
        _validar_contenedor(datos)
        libro = load_workbook(io.BytesIO(datos), read_only=True, keep_links=False)
        try:
            if set(libro.sheetnames) != {'Antecedentes', 'Instrucciones'}:
                raise ValidationError('Utilice las dos hojas de la plantilla institucional.')
            hoja = libro['Antecedentes']
            hoja.reset_dimensions()
            filas = hoja.iter_rows(values_only=True)
            if next(filas, ()) != COLUMNAS:
                raise ValidationError('El encabezado no coincide con la plantilla institucional.')
            return _validar_filas(filas)
        finally:
            libro.close()
    except (BadZipFile, DefusedXmlException, InvalidFileException, ParseError, KeyError, TypeError, ValueError,
            IndexError, OSError, RuntimeError, NotImplementedError) as error:
        raise ValidationError('El archivo no es una plantilla Excel válida.') from error


def _texto(valor):
    return '' if valor is None else str(valor).strip()


def _validar_filas(filas):
    errores, datos, claves = [], [], set()
    for numero, fila in enumerate(filas, 2):
        if numero > MAX_FILAS + 1:
            raise ValidationError('La plantilla admite hasta 300 filas, incluidas las filas intermedias vacías.')
        if not any(v is not None for v in fila):
            continue
        if len(fila) > len(COLUMNAS) and any(v is not None for v in fila[len(COLUMNAS):]):
            errores.append(f'Fila {numero}: hay datos fuera de las columnas de la plantilla.')
            continue
        valores = [_texto(v) for v in fila[:len(COLUMNAS)]]
        valores += [''] * (len(COLUMNAS) - len(valores))
        est, mat, ciclo, periodo, intento, modalidad, nota, resultado, referencia, motivo, obs = valores
        try:
            estudiante = Estudiante.objects.get(codigo_estudiante=est)
            materia = Materia.objects.get(codigo_materia=mat)
            nota = Decimal(nota.replace(',', '.')) if nota else None
            candidato = Antecedente(
                estudiante=estudiante, materia=materia, ciclo_original=int(ciclo), periodo_original=periodo,
                intento=int(intento or '1'), modalidad=modalidad, nota_final=nota, resultado=resultado,
                referencia=referencia, motivo_reconocimiento=motivo, observaciones=obs,
            )
            candidato.full_clean(exclude=('registrado_por', 'registrado_el'))
            clave = (estudiante.pk, materia.pk, candidato.ciclo_original,
                     candidato.periodo_original.casefold(), candidato.intento)
            if clave in claves:
                raise ValidationError('El intento está repetido en este archivo.')
        except (Estudiante.DoesNotExist, Materia.DoesNotExist):
            errores.append(f'Fila {numero}: código de estudiante o materia desconocido.')
        except (ValueError, InvalidOperation):
            errores.append(f'Fila {numero}: revise el ciclo, el intento y la calificación.')
        except ValidationError as error:
            errores.append(f'Fila {numero}: ' + ' '.join(error.messages))
        else:
            claves.add(clave)
            datos.append({
                'estudiante': estudiante.pk, 'materia': materia.pk, 'ciclo_original': candidato.ciclo_original,
                'periodo_original': candidato.periodo_original, 'intento': candidato.intento, 'modalidad': modalidad,
                'nota_final': str(nota) if nota is not None else None, 'resultado': resultado,
                'referencia': referencia, 'motivo_reconocimiento': motivo, 'observaciones': obs,
            })
    if errores:
        raise ValidationError(errores)
    if not datos:
        raise ValidationError('La plantilla no contiene antecedentes.')
    return datos


def preparar(actor, archivo):
    _autorizar(actor, 'ADMINISTRADOR')
    filas = extraer(archivo)
    huella = hashlib.sha256(json.dumps(sorted(filas, key=lambda f: json.dumps(f, sort_keys=True)),
                                      sort_keys=True).encode()).hexdigest()
    lote, _ = LoteAntecedentes.objects.get_or_create(
        huella=huella, defaults={'filas': filas, 'cantidad': len(filas),
                                 'preparado_por': actor, 'preparado_el': ahora()},
    )
    return lote


@transaction.atomic
def confirmar(actor, lote):
    _autorizar(actor, 'ADMINISTRADOR')
    lote = LoteAntecedentes.objects.select_for_update().get(pk=lote.pk)
    if lote.confirmado_el is not None:
        return lote.cantidad
    ids = {fila['estudiante'] for fila in lote.filas}
    estudiantes = {e.pk: e for e in Estudiante.objects.select_for_update()
                   .filter(pk__in=ids).order_by('pk')}
    materias = Materia.objects.in_bulk({fila['materia'] for fila in lote.filas})
    for datos in lote.filas:
        estudiante = estudiantes.get(datos['estudiante'])
        materia = materias.get(datos['materia'])
        if estudiante is None or materia is None:
            raise ValidationError('Un código de la vista previa ya no está disponible.')
        antecedente = _pendiente(actor, estudiante, {
            **datos, 'materia': materia,
            'nota_final': Decimal(datos['nota_final']) if datos['nota_final'] is not None else None,
        })
        antecedente.lote_importacion = lote
        antecedente.full_clean()
        antecedente.save()
        _auditar(actor, 'Importar', antecedente)
    lote.confirmado_el = ahora()
    lote.filas = []
    lote.save(update_fields=['confirmado_el', 'filas'])
    registrar(actor, 'Académico', 'Confirmar importación', 'Lote de antecedentes', lote.pk,
              despues={'campos': {'cantidad': lote.cantidad}})
    return lote.cantidad
