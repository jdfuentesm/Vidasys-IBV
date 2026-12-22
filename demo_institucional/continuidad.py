"""Preparación local del recorrido de aceptación institucional F10.2C.9."""

from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO

from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook

from academico import planes
from academico.antecedentes_excel import plantilla
from academico.models import CicloAcademico, Estudiante, Materia
from core.models import RelojDemo
from core.tiempo import usar_instante
from financiero import calendario, tarifas
from financiero.models import ReferenciaConcepto
from simulacion.generador import verificar_memoria

from .catalogo import MATERIAS
from .escenario import generar_demo_limpia

INICIO = date(2027, 1, 4)
FIN_PROPUESTO = date(2027, 6, 4)
PERSONAS = (
    ('Daniel', 'Herrera'), ('Sara', 'Martínez'), ('Samuel', 'Rivera'), ('Abigail', 'López'),
    ('Josué', 'Ramírez'), ('David', 'Hernández'), ('Ester', 'Morales'), ('Gabriel', 'Flores'),
    ('Rebeca', 'Castillo'), ('Andrés', 'Mendoza'),
)
PERIODOS_ORIGINALES = {1: '2025-2', 2: '2026-1', 3: '2026-2'}


@transaction.atomic
def preparar(fin=FIN_PROPUESTO):
    verificar_memoria()
    if fin < INICIO:
        raise ValueError('La fecha de cierre no puede ser anterior al inicio del período.')
    instante = timezone.make_aware(datetime.combine(INICIO, time(8)))
    with usar_instante(instante):
        escenario = generar_demo_limpia()
        directora = escenario.usuarios['DIRECTORA']
        conceptos = {r.clave: r.concepto for r in ReferenciaConcepto.objects.select_related('concepto')}
        for clave, importe in (('MATRICULA', '5.00'), ('MENSUALIDAD', '10.00'), ('GRADUACION', '50.00')):
            tarifas.programar(directora, conceptos[clave], Decimal(importe), INICIO, 'Tarifa de capacitación institucional.')
        materias = {m.codigo_materia: m for m in Materia.objects.all()}
        for numero in (2, 4):
            plan = planes.abrir_periodo(actor=directora, ciclo=CicloAcademico(
                nombre=f'DEMO continuidad · Ciclo {numero}', numero_ciclo=numero, anio=2027,
                fecha_inicio=INICIO, fecha_fin=fin,
            ))
            filas = [{'materia': materias[codigo].pk, 'maestro': escenario.maestros[docente].pk,
                      'modalidad': 'PRESENCIAL', 'horario': ''}
                     for codigo, _, docente, ciclo in MATERIAS if ciclo == numero]
            planes.guardar_borrador(actor=directora, ciclo_id=plan.ciclo_id, filas=filas, revision=1)
            planes.confirmar(actor=directora, ciclo_id=plan.ciclo_id, revision=2)
            calendario.guardar(plan.ciclo, {
                'version': 3, 'semestre': 1, 'emision': str(INICIO), 'matricula': str(INICIO),
                'meses': calendario.meses_semestre(2027, 1), 'dia_mensual': 15,
                'concepto_matricula': conceptos['MATRICULA'].pk,
                'concepto_mensualidad': conceptos['MENSUALIDAD'].pk,
            })
        escenario.estudiantes = [
            Estudiante.objects.create(nombres=nombres, apellidos=f'{apellidos} (DEMO)',
                                     estado='ACTIVO', fecha_ingreso=INICIO)
            for nombres, apellidos in PERSONAS
        ]
        RelojDemo.objects.update_or_create(pk=1, defaults={'instante': instante})
        return escenario


def libro_historico(estudiantes):
    libro = load_workbook(BytesIO(plantilla()))
    hoja = libro['Antecedentes']
    for indice, estudiante in enumerate(estudiantes):
        ciclos = (1,) if indice < 5 else (1, 2, 3)
        omitida = next(codigo for codigo, _, _, ciclo in reversed(MATERIAS) if ciclo == 3)
        for codigo, _, _, ciclo in MATERIAS:
            if ciclo not in ciclos or (indice == 9 and codigo == omitida):
                continue
            periodo = '2026-2' if indice < 5 else PERIODOS_ORIGINALES[ciclo]
            detallado = int(codigo[-1], 36) % 2 == 0
            hoja.append([
                estudiante.codigo_estudiante, codigo, ciclo, periodo, 1,
                'DETALLADO' if detallado else 'RECONOCIDO', 86.25 if detallado else None, 'APROBADA',
                f'Acta ficticia DEMO {periodo} {codigo}',
                None if detallado else 'Certificación ficticia preparada para la aceptación',
                'Dato de capacitación sin validez oficial',
            ])
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue(), hoja.max_row - 1
