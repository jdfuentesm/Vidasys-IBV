"""Supervisión: agregados autorizados, sin privilegios operativos ni datos personales."""
import json
import uuid
from datetime import date,time,timedelta
from decimal import Decimal
from unittest.mock import patch
from django.core.exceptions import PermissionDenied
from django.db import connection,DatabaseError
from django.test import TestCase,Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from academico.models import CicloAcademico,Curso,InscripcionCurso,SesionClase,Asistencia
from financiero import test_aportes as fixture, test_operaciones as operaciones_fixture
from financiero.models import Padrinazgo
from reportes.financiero_consultas import generar
from .models import Usuario
from .pastor import resumen


class PastorPrincipalTests(TestCase):
    @classmethod
    def setUpTestData(cls):fixture.AportesTests.setUpTestData.__func__(cls)
    crear_donante=fixture.AportesTests.crear_donante
    solicitar=fixture.AportesTests.solicitar
    aprobar=fixture.AportesTests.aprobar
    recibir=fixture.AportesTests.recibir

    def setUp(self):
        fixture.AportesTests.setUp(self)
        self.pastor=Usuario.objects.create_user('pastor-ensayo','pastor@example.test',None,rol='PASTOR_PRINCIPAL')
        self.estudiante.nombres='ALUMNO-CONFIDENCIAL';self.estudiante.save(update_fields=['nombres'])
        self.client.force_login(self.pastor);self.url=reverse('pastor_panel')
        self.parametros={'desde':'','hasta':''}

    def indicadores(self,**filtros):
        r=self.client.get(self.url,self.parametros|filtros)
        self.assertEqual(r.status_code,200)
        return dict(fila for b in r.context['bloques'] for fila in b['filas'])

    def test_inicio_panel_y_navegacion_restringida(self):
        for ruta in (reverse('dashboard'),self.url):
            r=self.client.get(ruta);self.assertContains(r,'Supervisión institucional')
            self.assertContains(r,'Descargar CSV agregado');self.assertContains(r,'solo lectura')
            for nombre in ('usuarios','estudiantes','finanzas_centro','direccion_pendientes','mis_cursos'):
                self.assertNotContains(r,'href="'+reverse(nombre)+'"')
        self.assertFalse(self.pastor.is_staff);self.assertFalse(self.pastor.is_superuser)

    def test_solo_pastor_activo_antes_de_consultar(self):
        alumno=Usuario.objects.create_user('supervision-alumno','sup-alumno@example.test',None,rol='ESTUDIANTE')
        for u in (self.secretaria,self.directora,self.admin,self.docente,alumno):
            self.client.force_login(u)
            with patch('core.pastor_views.resumen') as fuente:
                self.assertEqual(self.client.get(self.url).status_code,403);fuente.assert_not_called()
            with self.assertRaises(PermissionDenied):resumen(u,{})
        self.client.logout();self.assertEqual(self.client.get(self.url).status_code,302)
        self.pastor.estado_cuenta='INACTIVA';self.pastor.save(update_fields=['estado_cuenta'])
        with self.assertRaises(PermissionDenied):resumen(self.pastor,{})

    def test_cambio_de_rol_no_conserva_acceso(self):
        Usuario.objects.filter(pk=self.pastor.pk).update(rol='SECRETARIA')
        self.assertEqual(self.client.get(self.url).status_code,403)

    def test_get_head_csv_e_impresion_no_escriben(self):
        for formato in ('html','csv','imprimir'):
            with CaptureQueriesContext(connection) as qs:r=self.client.get(self.url,self.parametros|{'formato':formato})
            self.assertEqual(r.status_code,200)
            self.assertFalse([q for q in qs if q['sql'].lstrip().upper().startswith(('INSERT','UPDATE','DELETE','ALTER','CREATE','DROP'))])
            self.assertIn('no-store',r.headers['Cache-Control'])
        self.assertEqual(self.client.head(self.url).status_code,200)

    def test_post_put_delete_y_csrf_no_habilitan_operaciones(self):
        for metodo in ('post','put','patch','delete'):
            self.assertEqual(getattr(self.client,metodo)(self.url).status_code,405)
            self.assertEqual(getattr(self.client,metodo)(reverse('dashboard')).status_code,405)
        c=Client(enforce_csrf_checks=True);c.force_login(self.pastor)
        self.assertEqual(c.post(self.url,{'accion':'aprobar'}).status_code,403)

    def test_rutas_detalladas_y_operativas_siguen_denegadas(self):
        rutas=[reverse(n) for n in ('usuarios','estudiantes','finanzas_panel','finanzas_centro','caja_listado',
            'becas_listado','convenios_listado','aportes_panel','anulaciones_listado','operaciones_panel',
            'direccion_pendientes','mis_cursos','registrar_asistencia','registrar_calificacion','reportes')]
        rutas += [reverse('finanzas_pago',args=[self.estudiante.pk]),reverse('convenios_incumplimiento',args=[9999]),
            reverse('caja_apertura'),reverse('becas_detalle',args=[9999]),reverse('operaciones_egreso',args=[9999]),
            reverse('finanzas_reporte',args=['auditoria']),reverse('reportes_consultar',args=['calificaciones'])]
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(ruta).status_code,403)
                self.assertIn(self.client.post(ruta,{'accion':'APROBADA','estado':'INCUMPLIDO'}).status_code,(403,405))

    def test_indicadores_actuales_y_ciclo_vacio(self):
        n=self.indicadores()
        for clave,valor in [('Estudiantes activos',1),('Matrículas vigentes',1),('Maestros activos',1),('Cursos activos',6),('Cursos finalizados',0)]:self.assertEqual(n[clave],valor)
        otro=CicloAcademico.objects.create(nombre='III',numero_ciclo=3,anio=2026,fecha_inicio=date(2026,1,1),fecha_fin=date(2026,12,31),estado='ACTIVO')
        n=self.indicadores(ciclo=otro.pk)
        self.assertTrue(all(v==0 for v in n.values()))

    def test_finanzas_coherentes_con_fuentes_F7(self):
        self.recibir(monto='30')
        n=self.indicadores();f={}
        t=dict(generar('resultados',f)['totales']);c=dict(generar('cuentas',f)['totales'])
        self.assertEqual(n['Ingresos efectivos (USD)'],t['Ingresos vigentes verificados'])
        self.assertEqual(n['Egresos desembolsados (USD)'],t['Egresos desembolsados vigentes'])
        self.assertEqual(n['Resultado de efectivo (USD)'],t['Resultado de la selección'])
        self.assertEqual(n['Saldo financiero pendiente (USD)'],c['Saldo financiero pendiente'])
        self.assertEqual(n['Expedientes insolventes'],1)

    def test_saldo_cobertura_y_futuro_separados(self):
        inicio=timezone.localdate()+timedelta(days=2)
        self.aprobar(self.solicitar(inicio=inicio,limite=inicio+timedelta(days=20)))
        n=self.indicadores()
        self.assertEqual(n['Saldo financiero pendiente (USD)'],120)
        self.assertEqual(n['Cobertura efectiva de padrinazgo (USD)'],0)
        self.assertEqual(n['Reservas de inicio futuro, sin cobertura actual (USD)'],120)
        self.assertEqual(n['Compromisos pendientes de recepción, incluidos futuros (USD)'],120)
        self.assertEqual(n['Ingresos efectivos (USD)'],0);self.assertEqual(n['Expedientes insolventes'],1)

    def test_cobertura_iniciada_incluso_vencida_no_es_dinero(self):
        s=self.aprobar();Padrinazgo.objects.filter(pk=s.padrinazgo_id).update(fecha_fin=timezone.localdate()-timedelta(days=1))
        n=self.indicadores()
        self.assertEqual(n['Cobertura efectiva de padrinazgo (USD)'],120)
        self.assertEqual(n['A cargo del estudiante (USD)'],0)
        self.assertEqual(n['Expedientes solventes'],1);self.assertEqual(n['Ingresos efectivos (USD)'],0)

    def test_periodo_no_filtra_saldos_actuales(self):
        self.recibir(monto='30')
        n=self.indicadores(desde='2100-01-01',hasta='2100-01-31')
        self.assertEqual(n['Ingresos efectivos (USD)'],0)
        self.assertEqual(n['Saldo financiero pendiente (USD)'],120)
        self.assertEqual(n['Cursos activos'],6)
        n=self.indicadores(ciclo=self.ciclo.pk)
        self.assertEqual(n['Ingresos efectivos (USD)'],0)  # Donación general no atribuible a ciclo.

    def test_resultados_finales_no_reinterpretan_notas_provisionales(self):
        filas=list(InscripcionCurso.objects.order_by('pk'))
        estados=['APROBADA','REPROBADA_ACADEMICAMENTE','REPROBADA_POR_INASISTENCIA','CURSANDO']
        for i,estado in zip(filas,estados):InscripcionCurso.objects.filter(pk=i.pk).update(estado=estado)
        self.assertEqual(self.indicadores()['Aprobadas'],0)
        Curso.objects.filter(pk__in=[i.curso_id for i in filas[:4]]).update(estado='FINALIZADO')
        n=self.indicadores()
        for clave in ('Aprobadas','Reprobadas por nota','Reprobadas por inasistencia','Sin resultado definitivo registrado'):self.assertEqual(n[clave],1)
        self.assertEqual(n['Inscripciones en cursos finalizados'],4)

    def test_asistencia_solo_registros_y_periodo_de_sesion(self):
        i=InscripcionCurso.objects.first()
        for numero,estado in enumerate(['PRESENTE','AUSENTE_JUSTIFICADA','AUSENTE_INJUSTIFICADA'],1):
            s=SesionClase.objects.create(curso=i.curso,numero_clase=numero,fecha=timezone.localdate(),hora_inicio=time(8),hora_fin=time(9),estado='IMPARTIDA')
            Asistencia.objects.create(inscripcion=i,sesion=s,estado_asistencia=estado)
        n=self.indicadores()
        for clave in ('Presencias registradas','Ausencias justificadas','Ausencias injustificadas'):self.assertEqual(n[clave],1)
        n=self.indicadores(desde='2100-01-01',hasta='2100-01-31');self.assertEqual(n['Ausencias injustificadas'],0)

    def test_privacidad_html_contexto_csv_e_impresion(self):
        self.aprobar()
        marcadores=['ALUMNO-CONFIDENCIAL',self.estudiante.codigo_estudiante,'Padrino PRIVADO','privado@example.test','PRIVADO-777','DIRECCION-RESERVADA','NOTA-PRIVADA',self.matricula.numero_matricula]
        for formato in ('html','csv','imprimir'):
            r=self.client.get(self.url,self.parametros|{'formato':formato});self.assertEqual(r.status_code,200)
            for secreto in marcadores:self.assertNotContains(r,secreto)
            if formato!='csv':
                datos=r.context['bloques']
                self.assertTrue(all(set(b)=={'titulo','nota','filas'} for b in datos))
                for bloque in datos:
                    for etiqueta,valor in bloque['filas']:self.assertIsInstance(valor,(int,Decimal))
                self.assertFalse(any('/finanzas/' in str(b) for b in datos))
        self.assertEqual(self.client.get(self.url,{'formato':'json'}).status_code,400)

    def test_filtros_manipulados_invalidos_o_duplicados_no_revelan_datos(self):
        for params in ({'estudiante':self.estudiante.pk},{'donante':self.donante.pk},{'curso':1},
                       {'desde':'invalida'},{'desde':'2026-12-31','hasta':'2026-01-01'},{'ciclo':99999}):
            self.assertEqual(self.client.get(self.url,params).status_code,400)
        self.assertEqual(self.client.get(self.url+'?ciclo=1&ciclo=2').status_code,400)
        with self.assertRaises(PermissionDenied):resumen(self.pastor,{'estudiante':self.estudiante})

    def test_error_lectura_no_exporta_parciales(self):
        for formato in ('html','csv','imprimir'):
            with patch('core.pastor_views.resumen',side_effect=DatabaseError('PRIVADO-FALLO')):
                r=self.client.get(self.url,{'formato':formato})
            self.assertEqual(r.status_code,503);self.assertNotContains(r,'PRIVADO-FALLO',status_code=503)
            self.assertNotIn('bloques',r.context);self.assertNotContains(r,'Descargar CSV',status_code=503)

    def test_error_catalogo_ciclo_no_se_convierte_en_cero(self):
        with patch('core.pastor_views.FiltrosSupervision.as_div',side_effect=DatabaseError):r=self.client.get(self.url)
        self.assertEqual(r.status_code,503);self.assertNotIn('bloques',r.context)

    def test_csv_solo_dos_columnas_agregadas_e_impresion_sin_formulario(self):
        r=self.client.get(self.url,self.parametros|{'formato':'csv'})
        self.assertIn('attachment',r.headers['Content-Disposition'])
        import csv,io
        self.assertTrue(all(len(fila)<=2 for fila in csv.reader(io.StringIO(r.content.decode('utf-8-sig')))))
        self.assertNotIn('Código',r.content.decode());self.assertNotIn('Comprobante',r.content.decode())
        r=self.client.get(self.url,self.parametros|{'formato':'imprimir'})
        # Salir usa su propio POST/CSRF en el encabezado; el reporte no admite acciones.
        self.assertNotIn('<form', r.content.decode().split('<main', 1)[1])
        self.assertNotContains(r,'Descargar CSV')

    def test_egreso_solo_tras_desembolso_y_sin_fuga_de_beneficiario(self):
        self.recibir(monto='30')
        s=operaciones_fixture.OperacionesTests.solicitar(self)
        operaciones_fixture.OperacionesTests.aprobar(self,s)
        self.assertEqual(self.indicadores()['Egresos desembolsados (USD)'],0)
        operaciones_fixture.OperacionesTests.desembolsar(self,s=s)
        n=self.indicadores()
        self.assertEqual(n['Ingresos efectivos (USD)'],30)
        self.assertEqual(n['Egresos desembolsados (USD)'],5)
        self.assertEqual(n['Resultado de efectivo (USD)'],25)
        self.assertNotContains(self.client.get(self.url),'Proveedor ficticio')

    def test_becas_y_convenios_conservan_cifras_y_estado_canonico(self):
        from financiero import becas, convenios
        from financiero.models import CuotaConvenio
        s=becas.solicitar(usuario=self.secretaria,matricula_id=self.matricula.pk,porcentaje='50',conceptos=['MATRICULA','MENSUALIDAD'],alcance='AMBAS',justificacion='Ensayo',clave=uuid.uuid4())
        d=dict(usuario=self.directora,solicitud_id=s.pk,porcentaje='50',conceptos=['MATRICULA','MENSUALIDAD'],alcance='AMBAS',obligaciones=self.ids,observaciones='Ensayo')
        _,firma=becas.previsualizar(**d);becas.resolver(**d,decision='APROBADA',revision=firma)
        cuotas=[{'fecha':str(timezone.localdate()),'monto':'60'}]
        s=convenios.solicitar(usuario=self.secretaria,estudiante_id=self.estudiante.pk,obligaciones=self.ids,cuotas=cuotas,justificacion='Ensayo',clave=uuid.uuid4())
        d=dict(usuario=self.directora,solicitud_id=s.pk,obligaciones=self.ids,cuotas=cuotas,motivo='Ensayo')
        _,firma=convenios.previsualizar(**d);c=convenios.resolver(**d,decision='APROBADA',revision=firma).convenio
        n=self.indicadores()
        self.assertEqual(n['Becas otorgadas registradas'],1);self.assertEqual(n['Becas aplicadas (USD)'],60)
        self.assertEqual(n['Convenios vigentes'],1)
        CuotaConvenio.objects.filter(convenio=c).update(fecha_vencimiento=timezone.localdate()-timedelta(days=1))
        d=dict(usuario=self.directora,convenio_id=c.pk,motivo='Cuota vencida de ensayo',clave=uuid.uuid4())
        firma=convenios.declarar_incumplimiento(**d)['revision']
        convenios.declarar_incumplimiento(**d,revision=firma,confirmar=True)
        n=self.indicadores();self.assertEqual(n['Convenios incumplidos'],1)
        self.assertEqual(n['Convenios vigentes'],0);self.assertEqual(n['Expedientes insolventes'],1)
