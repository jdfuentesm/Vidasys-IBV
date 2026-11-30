"""Supervisión ejecutiva: proyección numérica permitida, sin expedientes ni acciones."""
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from academico.models import Curso, Maestro, Matricula, Asistencia
from reportes.consultas import inscripciones, periodo
from reportes.financiero_consultas import (movimientos, cuentas, beneficios, convenios,
    seleccion_estudiantes, seleccion_obligaciones)
from financiero.lectura import EstadoFinanciero, CERO


def resumen(usuario,filtros):
    if not usuario.is_active or usuario.rol!='PASTOR_PRINCIPAL':
        raise PermissionDenied('Supervisión reservada al Pastor Principal activo.')
    if set(filtros)-{'desde','hasta','ciclo'}:
        raise PermissionDenied('Supervisión solo admite filtros agregados de período y ciclo.')
    # Las fuentes originales pueden contener detalles privados internamente. Únicamente
    # se devuelven etiquetas estáticas y números; nunca sus filas, avisos, URLs o modelos.
    f={'ciclo':filtros.get('ciclo')};ctx=EstadoFinanciero(seleccion_estudiantes(f))
    efectivo=dict(movimientos(filtros)['totales'])
    saldos=dict(cuentas(f,ctx)['totales']);apoyos=beneficios(f,ctx);becas=dict(apoyos['totales'])
    convenios_actuales=convenios(f,ctx)['filas']
    obligaciones=seleccion_obligaciones(ctx,f)
    futuros=sum((ctx.reservas_futuras[r['obligacion'].pk] for r in obligaciones),CERO)
    cursos=Curso.objects.all();matriculas=Matricula.objects.filter(estado='ACTIVA')
    maestros=Maestro.objects.filter(estado='ACTIVO')
    if f['ciclo']:
        cursos=cursos.filter(ciclo=f['ciclo']);matriculas=matriculas.filter(ciclo=f['ciclo'])
        maestros=maestros.filter(pk__in=cursos.values('maestro_id'))
    registros=inscripciones(usuario,f)
    finales=dict(registros.filter(curso__estado='FINALIZADO').values('estado').annotate(n=Count('pk')).values_list('estado','n'))
    asistencia=periodo(Asistencia.objects.filter(inscripcion__in=registros),'sesion__fecha',filtros)
    marcas=dict(asistencia.values('estado_asistencia').annotate(n=Count('pk')).values_list('estado_asistencia','n'))
    solventes=sum(s['solvente'] for s in ctx.solvencias.values())
    def bloque(titulo,nota,filas):return {'titulo':titulo,'nota':nota,'filas':filas}
    return [
        bloque('Situación académica actual','Ciclo seleccionado; las fechas no reconstruyen una situación histórica.',[
            ('Estudiantes activos',sum(e.estado=='ACTIVO' for e in ctx.estudiantes)),
            ('Matrículas vigentes',matriculas.count()),('Maestros activos',maestros.count()),
            ('Cursos activos',cursos.filter(estado='ACTIVO').count()),
            ('Cursos finalizados',cursos.filter(estado='FINALIZADO').count())]),
        bloque('Resultados académicos consolidados','Se cuentan inscripciones en cursos finalizados, no personas. Las notas de cursos activos siguen siendo provisionales.',[
            ('Inscripciones en cursos finalizados',sum(finales.values())),
            ('Aprobadas',finales.get('APROBADA',0)),
            ('Reprobadas por nota',finales.get('REPROBADA_ACADEMICAMENTE',0)),
            ('Reprobadas por inasistencia',finales.get('REPROBADA_POR_INASISTENCIA',0)),
            ('Sin resultado definitivo registrado',sum(n for k,n in finales.items() if k not in ('APROBADA','REPROBADA_ACADEMICAMENTE','REPROBADA_POR_INASISTENCIA'))),
            ('Inscripciones en cursos activos',registros.filter(curso__estado='ACTIVO').count())]),
        bloque('Asistencia registrada en el período','Fecha de la sesión y ciclo seleccionado. Un registro ausente no se transforma en falta.',[
            ('Presencias registradas',marcas.get('PRESENTE',0)),('Ausencias justificadas',marcas.get('AUSENTE_JUSTIFICADA',0)),
            ('Ausencias injustificadas',marcas.get('AUSENTE_INJUSTIFICADA',0))]),
        bloque('Efectivo del período','Fechas efectivas y estado vigente al consultar. Con ciclo, solo aplicaciones atribuibles; ingresos y gastos generales no se reparten entre ciclos.',[
            ('Ingresos efectivos (USD)',efectivo['Ingresos vigentes verificados']),
            ('Egresos desembolsados (USD)',efectivo['Egresos desembolsados vigentes']),
            ('Resultado de efectivo (USD)',efectivo['Resultado de la selección']),
            ('Importes sin conciliación excluidos (USD)',efectivo['Importes sin conciliación excluidos'])]),
        bloque('Saldos y solvencia actuales','Sin corte histórico. La solvencia abarca todo el expediente seleccionado, incluidas deudas de otros ciclos e inactivos. No sumar coberturas o compromisos como ingresos.',[
            ('Saldo financiero pendiente (USD)',saldos['Saldo financiero pendiente']),
            ('A cargo del estudiante (USD)',saldos['A cargo del estudiante, incluido convenio y no vencido']),
            ('Cobertura efectiva de padrinazgo (USD)',saldos['Protección pendiente efectiva']),
            ('Compromisos pendientes de recepción, incluidos futuros (USD)',saldos['Compromisos activos de padrinos pendientes (informativo)']),
            ('Reservas de inicio futuro, sin cobertura actual (USD)',futuros),
            ('Expedientes solventes',solventes),('Expedientes insolventes',len(ctx.estudiantes)-solventes)]),
        bloque('Apoyos y convenios del ciclo','Situación actual y acumulados del ciclo; las fechas del período no filtran estas cifras. Becas no son egresos, compromisos no son dinero recibido y cuotas no son otra deuda.',[
            ('Becas otorgadas registradas',sum(r['celdas'][0]=='Beca' for r in apoyos['filas'])),
            ('Becas aplicadas (USD)',becas['Becas exoneradas']),
            ('Padrinazgos autorizados históricos',sum(r['celdas'][0]=='Padrinazgo' for r in apoyos['filas'])),
            ('Convenios vigentes',sum(r['celdas'][1]=='ACTIVO' for r in convenios_actuales)),
            ('Convenios incumplidos',sum(r['celdas'][1]=='INCUMPLIDO' for r in convenios_actuales))]),
    ]
