"""F9.3/F9.4: únicamente dentro del clúster privado del lanzador F9.1."""
import json
import unittest
import os
import getpass
import psycopg2
from pathlib import Path
import time
from collections import Counter
from unittest.mock import patch
from datetime import date
from django.apps import apps
from django.conf import settings
from django.db import connection,connections
from django.core.management import call_command
from django.db.migrations.executor import MigrationExecutor
from django.test.runner import DiscoverRunner

RAIZ=Path(__file__).resolve().parents[1]
BASES={'vidasys_f91_test','vidasys_f93_actualizacion','vidasys_f93_escenario'}


def verificar():
    from herramientas.probar_solvencia_pg import validar_cluster
    raiz=validar_cluster()
    if (connection.vendor!='postgresql' or connection.settings_dict['NAME'] not in BASES
        or connection.settings_dict['HOST']!=str(raiz/'socket')):
        raise RuntimeError('Integración solo en las bases nuevas del clúster privado.')
    with connection.cursor() as c:
        c.execute('SELECT current_database(),inet_server_addr()')
        nombre,direccion=c.fetchone()
        if nombre!=connection.settings_dict['NAME'] or direccion is not None:
            raise RuntimeError('Destino no sintético o conexión TCP no permitida.')


def cambiar_base(nombre):
    if nombre not in BASES:raise RuntimeError('Base de ensayo no autorizada.')
    connection.close();connection.settings_dict['NAME']=nombre
    settings.DATABASES['default']['NAME']=nombre
    connection.settings_dict['USER']=getpass.getuser()
    settings.DATABASES['default']['USER']=getpass.getuser()
    verificar()


def instalar(anterior=False):
    """Histórico sintético explícito; Django migra de verdad SOLO tablas administradas."""
    verificar()
    if connection.introspection.table_names():raise RuntimeError('La instalación exige una base vacía.')
    # Las FK históricas pueden apuntar a auth/tablas nuevas: diferir su DDL hasta
    # después de migrate evita fakear migraciones o recrear tablas managed=False.
    with connection.schema_editor() as editor:
        for label in ('core','academico','financiero'):
            for modelo in apps.get_app_config(label).get_models():
                if not modelo._meta.managed:editor.create_model(modelo)
        pendientes=list(editor.deferred_sql);editor.deferred_sql.clear()
    with connection.cursor() as c:
        c.execute('ALTER TABLE obligacion ADD COLUMN monto_final NUMERIC(10,2) GENERATED ALWAYS AS (monto_original-monto_descuento) STORED')
    if anterior:
        executor=MigrationExecutor(connection)
        objetivos=[(app,'0005_donaciones_padrinazgos') if app=='financiero' else (app,nombre)
                   for app,nombre in executor.loader.graph.leaf_nodes()]
        executor.migrate(objetivos)
    else:call_command('migrate',interactive=False,verbosity=0)
    with connection.cursor() as c:
        for sentencia in pendientes:c.execute(str(sentencia))
        archivos=['demo_restricciones.sql','15_funcion_solvencia_estudiante.sql']
        if not anterior:archivos.append('27_solvencia_saldos_iniciales.sql')
        archivos += ['16_vw_acceso_portal_estudiante.sql',
                     '17_vista_estado_cuenta_estudiante.sql' if anterior else '28_estado_cuenta_saldos_iniciales.sql',
                     '14_vw_resumen_cuenta_estudiante.sql']
        if not anterior:archivos.append('26_resumen_saldo_anuladas_f93.sql')
        archivos.append('demo_recalcular_estado.sql')
        for nombre in archivos:c.execute((RAIZ/'database/scripts'/nombre).read_text())
        c.execute('SELECT version()');version=c.fetchone()[0]
    return {'version':version,'migraciones':len(MigrationExecutor(connection).loader.applied_migrations),'esquema':'histórico sintético + migraciones Django reales'}


def rol_aplicacion():
    verificar()
    with connection.cursor() as c:
        c.execute("SELECT 1 FROM pg_roles WHERE rolname='vidasys_f93_app'")
        if not c.fetchone():c.execute('CREATE ROLE vidasys_f93_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS')
        c.execute('GRANT USAGE ON SCHEMA public TO vidasys_f93_app')
        c.execute('GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO vidasys_f93_app')
        c.execute('GRANT USAGE,SELECT,UPDATE ON ALL SEQUENCES IN SCHEMA public TO vidasys_f93_app')
    connection.close();connection.settings_dict['USER']='vidasys_f93_app'
    settings.DATABASES['default']['USER']='vidasys_f93_app'
    with connection.cursor() as c:
        c.execute('SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user')
        assert not any(c.fetchone())
    return 'vidasys_f93_app: sin superusuario, CREATEDB/CREATEROLE, replicación o bypass RLS'


def vaciar_fixtures():
    """Exclusivo de tests concurrentes: nunca acepta un destino persistente externo."""
    verificar()
    tablas=connection.introspection.table_names()
    tablas=[t for t in tablas if t!='django_migrations']
    # El rol de aplicación no recibe TRUNCATE. Solo el creador privado reinicia fixtures.
    creador=psycopg2.connect(dbname=connection.settings_dict['NAME'],user=getpass.getuser(),
        host=connection.settings_dict['HOST'],port='55493',connect_timeout=3)
    try:
        with creador:
            with creador.cursor() as c:
                c.execute('TRUNCATE '+','.join(connection.ops.quote_name(t) for t in tablas)+' RESTART IDENTITY CASCADE')
    finally:creador.close()


def actualizacion():
    import uuid
    from core.models import Usuario
    from academico.models import Estudiante
    from financiero.models import ConvenioPago,RevisionConvenio
    from financiero import test_aportes as fixture
    # El fixture usa los servicios F2-F6, no una copia de datos reales.
    class Datos:
        crear_donante=fixture.AportesTests.crear_donante
        solicitar=fixture.AportesTests.solicitar
        aprobar=fixture.AportesTests.aprobar
    Datos.client=__import__('django.test',fromlist=['Client']).Client()
    fixture.AportesTests.setUpTestData.__func__(Datos)
    obj=Datos();fixture.AportesTests.setUp(obj);s=obj.aprobar()
    from financiero.models import Obligacion
    Obligacion.objects.filter(pk=obj.ids[0]).update(estado='ANULADA')
    c=ConvenioPago.objects.create(estudiante=obj.estudiante,usuario_autoriza=obj.directora,
        fecha_convenio=date(2026,1,1),monto_convenido=20,numero_cuotas=1,estado='ACTIVO')
    nuevo=ConvenioPago.objects.create(estudiante=obj.estudiante,usuario_autoriza=obj.directora,
        fecha_convenio=date(2026,1,1),monto_convenido=20,numero_cuotas=1,estado='ACTIVO')
    for accion,destino in [('CANCELACION',None),('MODIFICACION',nuevo)]:
        RevisionConvenio.objects.create(clave=uuid.uuid4(),convenio=c,nuevo=destino,directora=obj.directora,
            accion=accion,motivo='Historial sintético previo',anteriores={'estado':'ACTIVO'},aplicados={})
    modelos=[m for label in ('core','academico','financiero') for m in apps.get_app_config(label).get_models()]
    antes={m._meta.label:list(m.objects.order_by('pk').values()) for m in modelos}
    with connection.cursor() as cur:
        cur.execute('SELECT estudiante_esta_solvente(%s,%s)',[obj.estudiante.pk,date(2026,11,22)])
        assert cur.fetchone()[0] is False  # SQL 15 aún no incorpora la cobertura.
        cur.execute('SELECT saldo_pendiente FROM vw_resumen_cuenta_estudiante WHERE id_estudiante=%s',[obj.estudiante.pk])
        assert cur.fetchone()[0]==120
        cur.execute((RAIZ/'database/scripts/25_solvencia_canonica_f91.sql').read_text())
        cur.execute((RAIZ/'database/scripts/26_resumen_saldo_anuladas_f93.sql').read_text())
    executor=MigrationExecutor(connection);executor.migrate(executor.loader.graph.leaf_nodes())
    for m in modelos:assert list(m.objects.order_by('pk').values())==antes[m._meta.label],m._meta.label
    with connection.cursor() as cur:
        cur.execute('SELECT estudiante_esta_solvente(%s,%s)',[obj.estudiante.pk,date(2026,11,22)])
        assert cur.fetchone()[0] is True
        cur.execute('SELECT saldo_pendiente FROM vw_resumen_cuenta_estudiante WHERE id_estudiante=%s',[obj.estudiante.pk])
        assert cur.fetchone()[0]==100
    RevisionConvenio.objects.create(clave=uuid.uuid4(),convenio=c,directora=obj.directora,
        accion='INCUMPLIMIENTO',motivo='Ensayo de constraint nuevo',anteriores={},aplicados={})
    return {'historial_previo_conservado':2,'tablas_datos_comparadas':len(modelos),
            'SQL15_sin_F6':False,'SQL25_con_F6':True,'migracion_0006':'aplicada sin pérdida de datos','saldo_resumen_SQL26':100,'saldo_anterior_incluia_anulada':120}


def escenario():
    from simulacion.generador import generar
    from simulacion.validacion import validar
    from core.models import Usuario
    from django.test import Client
    from django.test.utils import CaptureQueriesContext
    from academico.models import InscripcionCurso,Asistencia,Calificacion
    from reportes.financiero_consultas import generar as reporte
    # Se mantiene la guarda ordinaria SQLite. Esta sustitución SOLO actúa en este
    # proceso de ensayo tras verificar su clúster privado y base nueva.
    with patch('simulacion.generador.verificar_memoria',verificar),patch('simulacion.validacion.verificar_memoria',verificar):
        e=generar(semilla=711,referencia=date(2026,11,22));resultado=validar(e)
        with e.reloj_acotado():
            resumen={k:dict(reporte(k,{})['totales']) for k in ['resultados','cuentas']}
    medidas=[]
    for usuario,rutas in [('sim-directora',['/','/direccion/pendientes/','/reportes/finanzas/cuentas/']),
        ('sim-administrador',['/']),('sim-secretaria',['/','/finanzas/estudiantes/17/pago/']),
        ('sim-maestro-01',['/calificacion/?curso=1']),('sim-maestro-04',['/calificacion/?curso=4']),
        ('sim-pastor-principal',['/supervision/?desde=&hasta=']),('sim-estudiante-01',['/portal/','/portal/cuenta/'])]:
        client=Client();client.force_login(Usuario.objects.get(numero_usuario=usuario))
        for ruta in rutas:
            t=time.perf_counter()
            with CaptureQueriesContext(connection) as qs:r=client.get(ruta)
            assert r.status_code==200,(usuario,ruta,r.status_code)
            medidas.append({'rol':usuario.replace('sim-',''),'ruta':ruta,'ms':round((time.perf_counter()-t)*1000,2),'consultas':len(qs)})
    return {'resumen':e.resumen,'conciliacion':resultado['estado'],'comprobaciones':resultado['comprobaciones'],
            'totales':resumen,'medidas':medidas,'nota':'Fechas de generación 2026-11-22; mediciones usan reloj actual. Secuencias PostgreSQL pueden admitir huecos; no se sustituyen por contadores SQLite.'}


def ejecutar():
    verificar();informe={'motor':'PostgreSQL nativo','instalacion_nueva':instalar()}
    with connection.cursor() as c:
        for nombre in ('vidasys_f93_actualizacion','vidasys_f93_escenario'):
            c.execute('CREATE DATABASE '+connection.ops.quote_name(nombre))
    cambiar_base('vidasys_f93_actualizacion');informe['esquema_anterior']=instalar(anterior=True)
    informe['actualizacion']=actualizacion()
    cambiar_base('vidasys_f91_test');informe['rol_runtime']=rol_aplicacion()
    class Runner(DiscoverRunner):
        def build_suite(self,*a,**kw):
            original=super().build_suite(*a,**kw)
            excluidos={
              'financiero.test_operaciones.OperacionesTests.test_migracion_preserva_movimiento_y_cierre_f4_en_otra_memoria',
              'financiero.test_caja.CajaTests.test_migracion_solo_tablas_nuevas_y_esquema_creado',
              'academico.test_correcciones.CorreccionesTests.test_migracion_preserva_cancelaciones_existentes_en_memoria_independiente'}
            def filtrar(suite):
                for t in suite:
                    if isinstance(t,unittest.TestSuite):yield from filtrar(t)
                    elif t.id() not in excluidos:yield t
            informe['casos_SQLite_independiente_no_nativos']=sorted(excluidos)
            return unittest.TestSuite(filtrar(original))
        def run_suite(self,*a,**kw):
            resultado=super().run_suite(*a,**kw)
            informe['tests_nativos']={'ejecutadas':resultado.testsRun,'fallos':len(resultado.failures),'errores':len(resultado.errors),'omitidas':len(resultado.skipped)}
            from integracion.postgresql import RESULTADOS
            informe['concurrencia']=RESULTADOS
            return resultado
        def setup_databases(self,**kw):verificar();return {}
        def teardown_databases(self,*a,**kw):connection.close()
    labels=['financiero.test_solvencia_f91','financiero.test_incumplimiento_f92','core.test_integracion_f86',
        'financiero.test_becas','financiero.test_convenios','financiero.test_caja','financiero.test_operaciones',
        'financiero.test_aportes','academico.test_flujo','academico.test_correcciones','academico.test_solicitudes',
        'academico.test_presentacion_docente','academico.tests','academico.test_asistencia',
        'core.test_operativa','core.test_portal_presentacion','core.test_pastor','reportes.test_financieros','integracion.postgresql']
    fallos=Runner(verbosity=2,interactive=False).run_tests(labels)
    informe['fallos_tests_nativos']=fallos
    if not fallos:
        cambiar_base('vidasys_f93_escenario');informe['esquema_F71']=instalar();rol_aplicacion();informe['F71']=escenario()
    destino=os.environ.get('VIDASYS_PG_RESULTADO')
    if destino:Path(destino).write_text(json.dumps(informe,indent=2,ensure_ascii=False,default=str)+'\n')
    print(json.dumps(informe,ensure_ascii=False,default=str))
    return fallos
