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
    nomina = cargar_nomina()
    docentes = nomina['docentes']
    cuentas = {}
    for cuenta, rol in PERSONAL:
        usuario = escenario.usuario(cuenta, rol)
        escenario.usuarios.setdefault(rol, usuario)
        cuentas[cuenta] = usuario
    vinculos = {codigo: cuentas[cuenta] for cuenta, codigo in nomina.get('vinculos_docentes', {}).items()}
    escenario.maestros = {}
    for clave in DOCENTES:
        nombres, apellidos = docentes[clave]
        cuenta = vinculos.get(clave) or escenario.usuario(f'demo-doc-{clave}', 'MAESTRO')
        escenario.maestros[clave] = Maestro.objects.create(
            usuario=cuenta, nombres=nombres, apellidos=apellidos, pais='SV', estado='ACTIVO',
        )


def preparar_conceptos():
    matricula = ConceptoCobro.objects.create(nombre='MATRICULA', estado='ACTIVO', permite_abonos=False)
    mensualidad = ConceptoCobro.objects.create(nombre='MENSUALIDAD', estado='ACTIVO', permite_abonos=True)
    graduacion = ConceptoCobro.objects.create(
        nombre="DERECHOS DE GRADUACIÓN", estado="ACTIVO", permite_abonos=False,
    )
    ReferenciaConcepto.objects.bulk_create([
        ReferenciaConcepto(clave='MATRICULA', concepto=matricula),
        ReferenciaConcepto(clave='MENSUALIDAD', concepto=mensualidad),
        ReferenciaConcepto(clave='GRADUACION', concepto=graduacion),
    ])
    return matricula, mensualidad, graduacion


def preparar_materias():
    return {codigo: Materia.objects.create(
        codigo_materia=codigo, nombre=nombre, numero_ciclo_formativo=numero, estado='ACTIVA',
    ) for codigo, nombre, _, numero in MATERIAS}


def preparar_cursos(escenario):
    matricula, mensualidad, graduacion = preparar_conceptos()
    from simulacion.tarifas import historicas
    historicas([matricula, mensualidad], escenario.usuarios["DIRECTORA"], date(2026, 7, 1))
    directora = escenario.usuarios["DIRECTORA"]
    historicas([matricula], directora, escenario.inicio, "5.00")
    historicas([mensualidad], directora, escenario.inicio, "10.00")
    historicas([graduacion], directora, escenario.inicio, "50.00")
    materias = preparar_materias()
    escenario.ciclos, escenario.cursos = [], []
    for nivel, numero in enumerate((2, 4), 1):
        ciclo = CicloAcademico.objects.create(
            nombre=f'DEMO provisional · Año {nivel} · Ciclo {numero}', numero_ciclo=numero,
            anio=escenario.inicio.year, fecha_inicio=escenario.inicio, fecha_fin=escenario.fin, estado='ACTIVO',
        )
        escenario.ciclos.append(ciclo)
        calendario.guardar(ciclo, {
            'emision': str(escenario.inicio), 'matricula': str(escenario.inicio),
            'version': 3, 'semestre': 1, 'dia_mensual': 15,
            'meses': calendario.meses_semestre(escenario.inicio.year, 1),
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
