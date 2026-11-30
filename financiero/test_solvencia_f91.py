"""Contrato F9.1: mismos casos en SQLite y en el clúster PostgreSQL efímero.

Los resultados esperados son institucionales, no derivados del SQL bajo prueba.
Los cambios directos son fixtures históricos; las operaciones usan servicios reales.
"""
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from django.db import connection, DatabaseError, transaction
from django.test import TestCase, SimpleTestCase
from django.utils import timezone
from core.models import Usuario
from academico.models import Estudiante
from . import test_aportes as fixture, becas
from .consultas import solvente, solvente_sql, cuenta
from .lectura import EstadoFinanciero
from .models import Obligacion, Padrinazgo, CoberturaPadrinazgo, CuotaConvenio, ConvenioPago, Pago
from reportes.financiero_consultas import generar


class SolvenciaCanonicaF91Tests(TestCase):
    @classmethod
    def setUpTestData(cls):fixture.AportesTests.setUpTestData.__func__(cls)
    crear_donante=fixture.AportesTests.crear_donante
    solicitar=fixture.AportesTests.solicitar
    aprobar=fixture.AportesTests.aprobar
    recibir=fixture.AportesTests.recibir
    pago_pad=fixture.AportesTests.pago_pad
    anular=fixture.AportesTests.anular

    def setUp(self):
        self.reloj=patch('django.utils.timezone.localdate',return_value=timezone.localdate())
        self.reloj.start();self.addCleanup(self.reloj.stop)
        fixture.AportesTests.setUp(self)

    def comprobar(self,esperado):
        self.assertEqual(solvente_sql(self.estudiante),esperado)
        self.assertEqual(solvente(self.estudiante),esperado)
        self.assertEqual(EstadoFinanciero([self.estudiante]).solvencias[self.estudiante.pk]['solvente'],esperado)
        self.assertEqual(cuenta(self.estudiante)['solvente'],esperado)
        filas=generar('solvencia',{'estudiante':self.estudiante})['filas']
        self.assertEqual(filas[0]['celdas'][1]!='Insolvente',esperado)
        if connection.vendor=='postgresql':
            # Las vistas usan CURRENT_DATE; fijar sus casos en relación al reloj real.
            with connection.cursor() as c:
                c.execute('SELECT estudiante_esta_solvente(%s, %s)',[self.estudiante.pk,timezone.localdate()])
                self.assertEqual(c.fetchone()[0],esperado)
                c.execute('SELECT DISTINCT solvencia_actual FROM vw_estado_cuenta_estudiante WHERE id_estudiante=%s',[self.estudiante.pk])
                self.assertEqual(c.fetchall(),[('SOLVENTE' if esperado else 'INSOLVENTE',)])
                c.execute('SELECT solvencia_actual FROM vw_acceso_portal_estudiante WHERE id_estudiante=%s',[self.estudiante.pk])
                self.assertEqual(c.fetchone()[0],'SOLVENTE' if esperado else 'INSOLVENTE')
                c.execute('SELECT solvencia_actual FROM vw_resumen_cuenta_estudiante WHERE id_estudiante=%s',[self.estudiante.pk])
                self.assertEqual(c.fetchone()[0],'SOLVENTE' if esperado else 'INSOLVENTE')
                c.execute('SELECT saldo_pendiente FROM vw_resumen_cuenta_estudiante WHERE id_estudiante=%s',[self.estudiante.pk])
                self.assertEqual(c.fetchone()[0],cuenta(self.estudiante)['saldo_total'])

    def test_obligaciones_vencidas_sin_pago(self):self.comprobar(False)

    def test_limite_vencimiento_hoy_no_esta_vencida(self):
        Obligacion.objects.exclude(pk=self.ids[0]).update(estado='ANULADA')
        for dias,esperado in [(1,True),(0,True),(-1,False)]:
            with self.subTest(dias=dias):
                Obligacion.objects.filter(pk=self.ids[0]).update(fecha_vencimiento=timezone.localdate()+timedelta(days=dias))
                self.comprobar(esperado)

    def test_anuladas_no_exigen_pago(self):
        Obligacion.objects.update(estado='ANULADA');self.comprobar(True)

    def test_pago_parcial_completo_y_anulado(self):
        from .servicios import registrar_pago,reservar_recibo
        for monto,esperado in [('119',False),('1',True)]:
            # Desglose explícito de fixture, no nuevo reparto de cobro institucional.
            aplicaciones=[];falta=Decimal(monto)
            for o in self.obligaciones:
                saldo=next(f['saldo'] for f in cuenta(self.estudiante)['filas'] if f['obligacion'].pk==o.pk)
                importe=min(saldo,falta)
                if importe:aplicaciones.append((o.pk,importe));falta-=importe
            # Matrícula debe pagarse por completo; el remanente parcial es mensualidad.
            registrar_pago(usuario=self.secretaria,estudiante=self.estudiante,token=reservar_recibo(self.secretaria,self.estudiante),metodo='EFECTIVO',referencia=str(uuid.uuid4()),aplicaciones=aplicaciones)
            self.comprobar(esperado)
        Pago.objects.update(estado='ANULADO');self.comprobar(False)

    def test_beca_cincuenta_y_cien(self):
        s=becas.solicitar(usuario=self.secretaria,matricula_id=self.matricula.pk,porcentaje='50',conceptos=['MATRICULA','MENSUALIDAD'],alcance='AMBAS',justificacion='Ficticio',clave=uuid.uuid4())
        d=dict(usuario=self.directora,solicitud_id=s.pk,porcentaje='50',conceptos=['MATRICULA','MENSUALIDAD'],alcance='AMBAS',obligaciones=self.ids,observaciones='Ficticio')
        _,firma=becas.previsualizar(**d);becas.resolver(**d,decision='APROBADA',revision=firma)
        self.comprobar(False)
        # Alternativa histórica totalmente exonerada, sin acumular una segunda beca.
        Obligacion.objects.update(monto_descuento=20);self.comprobar(True)

    def test_padrinazgo_aprobado_sin_dinero(self):
        self.aprobar();self.comprobar(True)
        self.assertEqual((cuenta(self.estudiante)['saldo_total'],cuenta(self.estudiante)['cobertura_total']),(120,120))

    def test_compromiso_futuro_reserva_no_es_cobertura(self):
        s=self.aprobar();Padrinazgo.objects.filter(pk=s.padrinazgo_id).update(fecha_inicio=timezone.localdate()+timedelta(days=1))
        self.comprobar(False)
        detalle=EstadoFinanciero([self.estudiante])
        self.assertEqual(sum(f['reserva'] for f in detalle.filas),120)
        self.assertEqual(sum(f['cobertura'] for f in detalle.filas),0)

    def test_vencimiento_compromiso_no_retira_proteccion(self):
        s=self.aprobar();Padrinazgo.objects.filter(pk=s.padrinazgo_id).update(fecha_fin=timezone.localdate()-timedelta(days=1));self.comprobar(True)

    def test_cobertura_parcial_no_protege_otras_deudas(self):
        self.aprobar(self.solicitar(asignaciones=[(self.ids[0],Decimal('20'))]));self.comprobar(False)

    def test_cobertura_desactivada_o_solicitud_pendiente_no_protege(self):
        s=self.solicitar();self.comprobar(False)
        self.aprobar(s);self.comprobar(True)
        CoberturaPadrinazgo.objects.update(activa=False);self.comprobar(False)

    def test_recepcion_y_anulacion_restauran_pendiente_del_compromiso(self):
        s=self.aprobar();r=self.pago_pad(s)
        self.comprobar(True);self.assertEqual(cuenta(self.estudiante)['cobertura_total'],0)
        self.anular(r);self.comprobar(True)
        self.assertEqual(cuenta(self.estudiante)['cobertura_total'],120)

    def test_donacion_dirigida_completa_y_anulada(self):
        r=self.recibir(modalidad='DIRIGIDA',matricula_id=self.matricula.pk,monto='120',asignaciones=[(pk,Decimal('20')) for pk in self.ids])
        self.comprobar(True);self.anular(r);self.comprobar(False)

    def test_convenio_vigente_cuota_vencida_incumplido_y_cumplido(self):
        from .test_caja import CajaTests
        c=CajaTests.convenio(self);self.comprobar(True)
        CuotaConvenio.objects.filter(convenio=c).update(fecha_vencimiento=timezone.localdate()-timedelta(days=1));self.comprobar(False)
        CuotaConvenio.objects.filter(convenio=c).update(fecha_vencimiento=timezone.localdate()+timedelta(days=1))
        ConvenioPago.objects.filter(pk=c.pk).update(estado='INCUMPLIDO');self.comprobar(False)
        ConvenioPago.objects.filter(pk=c.pk).update(estado='CUMPLIDO');self.comprobar(True)
        ConvenioPago.objects.filter(pk=c.pk).update(estado='CANCELADO');self.comprobar(False)

    def test_pad_no_ignora_incumplimiento_ni_cuotas_vencidas(self):
        # Cruce histórico incoherente: los nuevos servicios F6 lo bloquean, pero
        # la consulta nunca debe convertir el padrinazgo en excepción al convenio.
        self.aprobar()
        c=ConvenioPago.objects.create(estudiante=self.estudiante,usuario_autoriza=self.directora,fecha_convenio=timezone.localdate(),monto_convenido='1',numero_cuotas=1,estado='INCUMPLIDO')
        self.comprobar(False)
        ConvenioPago.objects.filter(pk=c.pk).update(estado='ACTIVO')
        CuotaConvenio.objects.create(convenio=c,numero_cuota=1,fecha_vencimiento=timezone.localdate()-timedelta(days=1),monto_cuota='1',estado='PENDIENTE')
        self.comprobar(False)

    def test_portal_revalida_resultado_canonico(self):
        u=Usuario.objects.create_user('f91-ficticio','f91@example.test',None,rol='ESTUDIANTE')
        Estudiante.objects.filter(pk=self.estudiante.pk).update(usuario=u)
        self.client.force_login(u)
        self.assertEqual(self.client.get('/portal/academico/').status_code,403)
        self.aprobar();self.assertEqual(self.client.get('/portal/academico/').status_code,200)
        CoberturaPadrinazgo.objects.update(activa=False)
        self.assertEqual(self.client.get('/portal/academico/').status_code,403)

    def test_identidad_inexistente_no_es_solvente(self):
        fantasma=Estudiante(pk=999999999)
        with self.assertRaises(DatabaseError):
            with transaction.atomic():solvente_sql(fantasma)


class GuardasPostgreSQLF91Tests(SimpleTestCase):
    def test_sin_binarios_no_arranca_ni_conecta(self):
        from herramientas import probar_solvencia_pg as herramienta
        with patch('sys.argv',['probar_solvencia_pg.py']),patch.object(herramienta.shutil,'which',return_value=None),patch.object(herramienta.subprocess,'run') as ejecutar:
            self.assertEqual(herramienta.main(),2)
            ejecutar.assert_not_called()

    def test_worker_rechaza_destino_no_creado_por_el_lanzador(self):
        from herramientas import probar_solvencia_pg as herramienta
        with patch.dict('os.environ',{'VIDASYS_F91_CLUSTER':'/no-autorizado','VIDASYS_F91_TOKEN':''}):
            with self.assertRaises(RuntimeError):herramienta.worker()
