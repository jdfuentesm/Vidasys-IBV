"""F9.4: conexiones PostgreSQL distintas y contención observada en el servidor.
Solo ejecutable desde herramientas/probar_solvencia_pg.py --integracion.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date,time,timedelta
from decimal import Decimal
from threading import Barrier
from time import monotonic,sleep
import uuid
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.db import connection,connections,transaction,DatabaseError,IntegrityError
from django.test import TransactionTestCase,Client
from django.urls import reverse
from django.utils import timezone
from core.models import Usuario
from academico.models import (Estudiante,Curso,Matricula,InscripcionCurso,SesionClase,Asistencia,Calificacion,SolicitudAcademica)
from financiero.models import (Pago,Obligacion,MovimientoCaja,Caja,RevisionConvenio,ConvenioPago,CuotaConvenio,AplicacionBeca)
from financiero import caja,becas,aportes,convenios,anulaciones,test_aportes as fixture
from financiero.servicios import registrar_pago,reservar_recibo
from financiero.consultas import importes,solvente
from herramientas.integracion_pg import verificar,vaciar_fixtures

RESULTADOS=[]


class BaseConcurrente(TransactionTestCase):
    @classmethod
    def _fixture_setup(cls):vaciar_fixtures()
    def _fixture_teardown(self):pass  # Próximo caso usa TRUNCATE guardado, solo en la BD sintética.

    def correr(self,funciones,modelo,pk):
        verificar();barrera=Barrier(3);pids=[]
        def ejecutar(fn):
            connections.close_all()
            try:
                with connection.cursor() as c:
                    c.execute("SET lock_timeout='8s'");c.execute("SET statement_timeout='20s'")
                    c.execute('SELECT pg_backend_pid()');pids.append(c.fetchone()[0])
                barrera.wait(timeout=10)
                try:return ('ok',fn())
                except ValidationError as e:return ('rechazada',e.messages)
            finally:connections.close_all()
        pool=ThreadPoolExecutor(max_workers=2)
        try:
            with transaction.atomic():
                modelo.objects.select_for_update().get(pk=pk)
                futuros=[pool.submit(ejecutar,fn) for fn in funciones]
                barrera.wait(timeout=10)
                limite=monotonic()+4;esperando=0
                while monotonic()<limite:
                    with connection.cursor() as c:
                        c.execute("SELECT count(*) FROM pg_stat_activity WHERE pid=ANY(%s) AND wait_event_type='Lock'",[pids])
                        esperando=c.fetchone()[0]
                    if esperando==2:break
                    sleep(.02)
                self.assertEqual(esperando,2,'No se reprodujo contención de ambas conexiones.')
            resultados=[f.result(timeout=25) for f in futuros]
        finally:pool.shutdown(wait=True,cancel_futures=True)
        self.assertEqual(len(set(pids)),2)
        RESULTADOS.append({'caso':self._testMethodName,'conexiones_distintas':2,'esperas_lock_observadas':esperando,'resultados':[r[0] for r in resultados]})
        return resultados


class FinanzasConcurrentes(BaseConcurrente):
    crear_donante=fixture.AportesTests.crear_donante
    solicitar=fixture.AportesTests.solicitar
    aprobar=fixture.AportesTests.aprobar
    def setUp(self):
        fixture.AportesTests.setUpTestData.__func__(type(self));fixture.AportesTests.setUp(self)
        caja.abrir(usuario=self.admin,clave=uuid.uuid4(),fondo='0')

    def pagar(self,usuario=None,token=None,monto='20'):
        u=usuario or self.secretaria
        return registrar_pago(usuario=u,estudiante=self.estudiante,token=token or reservar_recibo(u,self.estudiante),
            metodo='EFECTIVO',referencia='Ensayo nativo F94',aplicaciones=[(self.mensualidad.pk,Decimal(monto))])

    def convenio(self):
        cuotas=[{'fecha':str(timezone.localdate()),'monto':'120'}]
        s=convenios.solicitar(usuario=self.secretaria,estudiante_id=self.estudiante.pk,obligaciones=self.ids,
            cuotas=cuotas,justificacion='Ensayo nativo',clave=uuid.uuid4())
        d=dict(usuario=self.directora,solicitud_id=s.pk,obligaciones=self.ids,cuotas=cuotas,motivo='Ensayo')
        _,revision=convenios.previsualizar(**d)
        return convenios.resolver(**d,decision='APROBADA',revision=revision).convenio

    def test_mismo_recibo_solo_un_pago_y_movimiento(self):
        token=reservar_recibo(self.secretaria,self.estudiante)
        r=self.correr([lambda:self.pagar(token=token)]*2,Estudiante,self.estudiante.pk)
        self.assertEqual([x[0] for x in r],['ok','ok'])
        self.assertEqual({x[1][0].pk for x in r},{Pago.objects.get().pk})
        self.assertEqual(Pago.objects.count(),1);self.assertEqual(MovimientoCaja.objects.count(),1)

    def test_dos_operadores_no_superan_mismo_saldo(self):
        tokens=[reservar_recibo(u,self.estudiante) for u in [self.secretaria,self.admin]]
        r=self.correr([lambda:self.pagar(self.secretaria,tokens[0]),lambda:self.pagar(self.admin,tokens[1])],Estudiante,self.estudiante.pk)
        self.assertEqual(sorted(x[0] for x in r),['ok','rechazada'])
        self.assertEqual(Pago.objects.count(),1);self.assertEqual(importes(self.mensualidad)[2],0)

    def test_cierre_caja_y_cobro_no_pierden_efectivo(self):
        datos=dict(usuario=self.secretaria,caja_id=self.caja.pk,contado='10',observaciones='Ensayo')
        _,firma=caja.preparar_cierre(**datos);token=reservar_recibo(self.secretaria,self.estudiante)
        r=self.correr([lambda:caja.cerrar(**datos,revision=firma),lambda:self.pagar(token=token,monto='5')],Caja,self.caja.pk)
        self.assertEqual(sorted(x[0] for x in r),['ok','rechazada'])
        self.caja.refresh_from_db()
        self.assertEqual(Pago.objects.count(),0 if self.caja.estado=='CERRADA' else 1)
        self.assertEqual(Decimal(caja.totales(self.caja)['esperado']),10 if self.caja.estado=='CERRADA' else 15)

    def test_beca_y_cobro_compiten_sin_sobreaplicacion(self):
        s=becas.solicitar(usuario=self.secretaria,matricula_id=self.matricula.pk,porcentaje='100',conceptos=['MENSUALIDAD'],alcance='AMBAS',justificacion='Ensayo',clave=uuid.uuid4())
        d=dict(usuario=self.directora,solicitud_id=s.pk,porcentaje='100',conceptos=['MENSUALIDAD'],alcance='AMBAS',obligaciones=[self.mensualidad.pk],observaciones='Ensayo')
        _,firma=becas.previsualizar(**d);token=reservar_recibo(self.secretaria,self.estudiante)
        r=self.correr([lambda:becas.resolver(**d,decision='APROBADA',revision=firma),lambda:self.pagar(token=token)],Estudiante,self.estudiante.pk)
        self.assertEqual(sorted(x[0] for x in r),['ok','rechazada'])
        self.assertEqual(Pago.objects.count()+AplicacionBeca.objects.count(),1)
        self.assertEqual(importes(self.mensualidad)[2],0)

    def test_padrinazgo_y_cobro_no_reservan_y_cobran_mismo_importe(self):
        s=self.solicitar();d=dict(usuario=self.directora,solicitud_id=s.pk,decision='APROBADA')
        firma=aportes.resolver(**d);token=reservar_recibo(self.secretaria,self.estudiante)
        r=self.correr([lambda:aportes.resolver(**d,revision=firma,confirmar=True),lambda:self.pagar(token=token)],Estudiante,self.estudiante.pk)
        self.assertEqual(sorted(x[0] for x in r),['ok','rechazada'])
        s.refresh_from_db()
        self.assertEqual(Pago.objects.count(),0 if s.estado=='APROBADA' else 1)

    def test_misma_autorizacion_convenio_no_duplica_plan(self):
        cuotas=[{'fecha':str(timezone.localdate()),'monto':'120'}]
        s=convenios.solicitar(usuario=self.secretaria,estudiante_id=self.estudiante.pk,obligaciones=self.ids,cuotas=cuotas,justificacion='Ensayo',clave=uuid.uuid4())
        d=dict(usuario=self.directora,solicitud_id=s.pk,obligaciones=self.ids,cuotas=cuotas,motivo='Ensayo')
        _,firma=convenios.previsualizar(**d)
        r=self.correr([lambda:convenios.resolver(**d,decision='APROBADA',revision=firma)]*2,Estudiante,self.estudiante.pk)
        self.assertTrue(all(x[0]=='ok' for x in r));self.assertEqual(ConvenioPago.objects.count(),1)
        self.assertEqual(CuotaConvenio.objects.count(),1);self.assertEqual(Obligacion.objects.count(),6)

    def test_pago_e_incumplimiento_terminan_cumplidos_sin_reabrir(self):
        c=self.convenio();q=c.cuotas.get()
        CuotaConvenio.objects.filter(pk=q.pk).update(fecha_vencimiento=timezone.localdate()-timedelta(days=1))
        d=dict(usuario=self.directora,convenio_id=c.pk,motivo='Cuota vencida de ensayo',clave=uuid.uuid4())
        firma=convenios.declarar_incumplimiento(**d)['revision'];token=reservar_recibo(self.secretaria,self.estudiante)
        def abonar():return convenios.registrar_abono(usuario=self.secretaria,convenio_id=c.pk,token=token,metodo='EFECTIVO',referencia='Ensayo',cuotas=[(q.pk,Decimal('120'))],obligaciones=[(pk,Decimal('20')) for pk in self.ids])
        r=self.correr([lambda:convenios.declarar_incumplimiento(**d,revision=firma,confirmar=True),abonar],Estudiante,self.estudiante.pk)
        self.assertEqual(r[1][0],'ok');c.refresh_from_db();self.assertEqual(c.estado,'CUMPLIDO')
        self.assertTrue(solvente(self.estudiante));self.assertLessEqual(RevisionConvenio.objects.count(),1)

    def test_anulacion_repetida_restaura_saldo_una_vez(self):
        pago=self.pagar()[0]
        s=anulaciones.solicitar(usuario=self.secretaria,pago_id=pago.pk,motivo='Ensayo',clave=uuid.uuid4())
        firma=anulaciones.previsualizar(usuario=self.directora,solicitud_id=s.pk)
        r=self.correr([lambda:anulaciones.resolver(usuario=self.directora,solicitud_id=s.pk,decision='APROBADA',revision=firma)]*2,Caja,self.caja.pk)
        self.assertTrue(all(x[0]=='ok' for x in r));pago.refresh_from_db()
        self.assertEqual(pago.estado,'ANULADO');self.assertEqual(importes(self.mensualidad)[2],20)
        self.assertEqual(MovimientoCaja.objects.count(),1)

    def test_matricula_simultanea_no_duplica_inscripciones_u_obligaciones(self):
        from academico.flujo import matricular
        e=Estudiante.objects.create(codigo_estudiante='F94-NUEVO',nombres='Persona ficticia',apellidos='Ensayo',fecha_ingreso=date(2026,1,1),estado='ACTIVO')
        d=dict(estudiante=e,ciclo=self.ciclo,numero_matricula='F94-MAT',fecha_matricula=date(2026,1,2))
        from financiero.calendario import legado_sintetico
        def matricular_ensayo():
            with legado_sintetico():
                return matricular(**d)
        r=self.correr([matricular_ensayo]*2,Estudiante,e.pk)
        self.assertTrue(all(x[0]=='ok' for x in r));m=Matricula.objects.get(estudiante=e)
        self.assertEqual(m.inscripciones.count(),6);self.assertEqual(m.obligaciones.count(),6)

    def test_rollback_real_si_falla_movimiento_de_pago(self):
        with patch.object(MovimientoCaja.objects,'create',side_effect=DatabaseError('Fallo ficticio posterior a detalles')):
            with self.assertRaises(DatabaseError):self.pagar()
        self.assertEqual(Pago.objects.count(),0);self.assertEqual(importes(self.mensualidad)[2],20)

    def test_restricciones_unicidad_check_y_fk_en_servidor(self):
        pago=self.pagar()[0]
        codigos=[]
        for sql,params in [
            ('INSERT INTO movimiento_caja(caja_id,operador_id,metodo,importe,referencia,fecha) VALUES(%s,%s,%s,%s,%s,NOW())',[self.caja.pk,self.secretaria.pk,'EFECTIVO',1,'Ensayo']),
            ('INSERT INTO detalle_pago(id_pago,id_obligacion,monto_aplicado) VALUES(%s,%s,%s)',[pago.pk,99999999,1]),
            ('INSERT INTO detalle_pago(id_pago,id_obligacion,monto_aplicado) VALUES(%s,%s,%s)',[pago.pk,self.mensualidad.pk,1])]:
            try:
                with transaction.atomic():
                    with connection.cursor() as c:c.execute(sql,params);c.execute('SET CONSTRAINTS ALL IMMEDIATE')
            except IntegrityError as e:codigos.append(e.__cause__.pgcode)
        self.assertEqual(codigos,['23514','23503','23505'])


class AcademicoConcurrente(BaseConcurrente):
    def setUp(self):
        from academico import test_correcciones as f
        from academico.test_flujo import FlujoAcademicoTests
        FlujoAcademicoTests.setUpTestData.__func__(type(self))
        f.CorreccionesTests.setUp(self)
    def recargar(self):
        from academico.test_correcciones import CorreccionesTests
        return CorreccionesTests.recargar(self)
    def componentes(self,**kw):
        from academico.test_correcciones import CorreccionesTests
        return CorreccionesTests.componentes(self,**kw)
    def solicitar(self,**kw):
        from academico.test_correcciones import CorreccionesTests
        return CorreccionesTests.solicitar(self,**kw)

    def activo(self):
        curso=self.cursos[1];i=InscripcionCurso.objects.get(curso=curso,matricula__estudiante=self.estudiante)
        for n in range(1,6):
            s=SesionClase.objects.create(curso=curso,numero_clase=n,fecha=date(2026,2,n),hora_inicio=time(8),hora_fin=time(9),estado='IMPARTIDA')
            Asistencia.objects.create(inscripcion=i,sesion=s,estado_asistencia='PRESENTE')
        return curso,i

    def datos_nota(self,client,curso,i):
        r=client.get('/calificacion/',{'curso':curso.pk});f=r.context['filas'][0]['form']
        componentes=dict(nota_asistencia='40',nota_uniforme='20',nota_participacion='20',nota_companerismo='20',puntos_extras='0',tarea_1='75',examen_1='75',tarea_2='75',examen_2='75')
        return {'curso':curso.pk,'inscripciones':[i.pk],f'nota-{i.pk}-revision':f.initial['revision']}|{f'nota-{i.pk}-{k}':v for k,v in componentes.items()}

    def test_asistencia_y_nota_provisional_conservan_estado_cursando(self):
        curso,i=self.activo();s=curso.sesiones.first()
        clientes=[Client(),Client()]
        for c in clientes:c.force_login(self.docente)
        notas=self.datos_nota(clientes[0],curso,i)
        r=clientes[1].get('/asistencia/',{'curso':curso.pk,'sesion':s.pk});fila=r.context['filas'][0]
        asistencia={'curso':curso.pk,'sesion':s.pk,'inscripciones':[i.pk],f'asistencia-{i.pk}-revision':fila['form'].initial['revision'],f'asistencia-{i.pk}-estado_asistencia':'AUSENTE_JUSTIFICADA',f'asistencia-{i.pk}-observaciones':'Ensayo'}
        r=self.correr([lambda:clientes[0].post('/calificacion/',notas),lambda:clientes[1].post('/asistencia/',asistencia)],Curso,curso.pk)
        self.assertTrue(all(x[0]=='ok' and x[1].status_code==302 for x in r))
        i.refresh_from_db();self.assertEqual(i.estado,'CURSANDO')
        self.assertEqual(Calificacion.objects.get(inscripcion=i).nota_final,80)

    def test_cierre_y_guardado_ordinario_no_editan_despues_de_finalizar(self):
        from academico.flujo import cerrar_curso,firma_cierre
        curso,i=self.activo();c=Client();c.force_login(self.docente)
        datos=self.datos_nota(c,curso,i);self.assertEqual(c.post('/calificacion/',datos).status_code,302)
        datos=self.datos_nota(c,curso,i)
        firma=firma_cierre(curso,list(curso.sesiones.order_by('numero_clase')))
        r=self.correr([lambda:cerrar_curso(curso.pk,self.docente,firma),lambda:c.post('/calificacion/',datos)],Curso,curso.pk)
        self.assertEqual(r[0][0],'ok');curso.refresh_from_db();i.refresh_from_db()
        self.assertEqual(curso.estado,'FINALIZADO');self.assertEqual(i.estado,'APROBADA')
        self.assertIn(r[1][1].status_code,(302,403))
        self.assertEqual(c.post('/calificacion/',datos).status_code,403)

    def test_correccion_aprobada_simultaneamente_solo_una_resolucion(self):
        from academico.solicitudes import decidir
        s=self.solicitar();fecha=self.nota.fecha_registro;asistencia=list(Asistencia.objects.order_by('pk').values())
        r=self.correr([lambda:decidir(solicitud_id=s.pk,usuario=self.directora,decision='APROBADA')]*2,Curso,self.curso.pk)
        self.assertTrue(all(x[0]=='ok' for x in r));self.nota.refresh_from_db()
        self.assertEqual(self.nota.nota_final,71);self.assertEqual(self.nota.fecha_registro,fecha)
        self.assertEqual(SolicitudAcademica.objects.count(),1)
        self.assertEqual(list(Asistencia.objects.order_by('pk').values()),asistencia)
