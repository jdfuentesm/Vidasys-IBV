"""Construcción del catálogo y cursos compartida entre destinos autorizados."""

from datetime import date, time, timedelta

from academico import flujo
from academico.models import CicloAcademico, Curso, Maestro, Materia
from financiero import calendario
from financiero.models import ConceptoCobro, ReferenciaConcepto

from .catalogo import DOCENTES, MATERIAS, PERSONAL
from .nomina import cargar_nomina


def mes(fecha, desplazamiento):
    numero = fecha.year * 12 + fecha.month - 1 + desplazamiento
    return date(numero // 12, numero % 12 + 1, 1)


def preparar_personal(escenario):
    docentes = cargar_nomina()['docentes']
    for cuenta, rol in PERSONAL:
        usuario = escenario.usuario(cuenta, rol)
        escenario.usuarios.setdefault(rol, usuario)
    escenario.maestros = {}
    for clave in DOCENTES:
        nombres, apellidos = docentes[clave]
        cuenta = escenario.usuario(f'demo-doc-{clave}', 'MAESTRO')
        escenario.maestros[clave] = Maestro.objects.create(
            usuario=cuenta, nombres=nombres, apellidos=apellidos, pais='SV', estado='ACTIVO',
        )


def preparar_conceptos():
    matricula = ConceptoCobro.objects.create(nombre='MATRICULA', estado='ACTIVO', permite_abonos=False)
    mensualidad = ConceptoCobro.objects.create(nombre='MENSUALIDAD', estado='ACTIVO', permite_abonos=True)
    ReferenciaConcepto.objects.bulk_create([
        ReferenciaConcepto(clave='MATRICULA', concepto=matricula),
        ReferenciaConcepto(clave='MENSUALIDAD', concepto=mensualidad),
    ])
    return matricula, mensualidad


def preparar_materias():
    return {codigo: Materia.objects.create(
        codigo_materia=codigo, nombre=nombre, numero_ciclo_formativo=numero, estado='ACTIVA',
    ) for codigo, nombre, _, numero in MATERIAS}


def preparar_cursos(escenario):
    matricula, mensualidad = preparar_conceptos()
    from simulacion.tarifas import historicas
    historicas([matricula, mensualidad], escenario.usuarios["DIRECTORA"], date(2026, 7, 1))
    historicas([matricula, mensualidad], escenario.usuarios["DIRECTORA"], escenario.inicio, "10.00")
    materias = preparar_materias()
    escenario.ciclos, escenario.cursos = [], []
    for nivel, numero in enumerate((2, 4), 1):
        ciclo = CicloAcademico.objects.create(
            nombre=f'DEMO provisional · Año {nivel} · Ciclo {numero}', numero_ciclo=numero,
            anio=escenario.inicio.year, fecha_inicio=escenario.inicio, fecha_fin=escenario.fin, estado='ACTIVO',
        )
        escenario.ciclos.append(ciclo)
        calendario.guardar(ciclo, {
            'emision': str(escenario.inicio), 'matricula': str(escenario.inicio + timedelta(days=9)),
            'version': 2, 'dia_mensual': 10,
            'meses': [mes(escenario.inicio, n).strftime('%Y-%m') for n in range(6)],
            'concepto_matricula': matricula.pk, 'concepto_mensualidad': mensualidad.pk,
        })
        codigos = [(codigo, docente) for codigo, _, docente, grupo in MATERIAS if grupo == numero]
        for indice, (codigo, docente) in enumerate(codigos):
            curso = Curso(
                materia=materias[codigo], maestro=escenario.maestros[docente], ciclo=ciclo,
                fecha_inicio=escenario.inicio, fecha_fin=escenario.fin, modalidad='PRESENCIAL',
                estado='ACTIVO',
            )
            curso.full_clean()
            curso.save()
            escenario.cursos.append(curso)
            inicio = escenario.inicio + timedelta(days=7 if indice < 3 else 55)
            filas = flujo.propuesta(inicio, 'semanal', time(8 + indice + 6 * (nivel - 1)), 60)
            flujo.guardar_calendario(
                curso.pk, curso.maestro.usuario, filas, flujo.firma_calendario(curso, []),
            )
