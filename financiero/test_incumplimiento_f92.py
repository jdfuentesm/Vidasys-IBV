"""F9.2: declaración institucional, SQLite en memoria y datos ficticios."""
import importlib
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import DatabaseError, IntegrityError, transaction, connection
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from core.models import Usuario
from . import convenios, becas, test_aportes as fixture
from .consultas import solvente
from .models import (ConvenioPago, CuotaConvenio, RevisionConvenio, Obligacion, Pago,
    DetallePago, MovimientoCaja, AplicacionPagoCuota, Beca, AplicacionBeca, CoberturaPadrinazgo)
from . import test_convenios as convenio_fixture


class IncumplimientoF92Tests(TestCase):
    @classmethod
    def setUpTestData(cls):fixture.AportesTests.setUpTestData.__func__(cls)
    crear_donante=fixture.AportesTests.crear_donante
    pagar=convenio_fixture.ConveniosTests.pagar
    desglose_fixture=convenio_fixture.ConveniosTests.desglose_fixture

    def setUp(self):
        fixture.AportesTests.setUp(self)
        self.clave=uuid.uuid4();self.motivo='Cuota vencida con pendiente, ensayo ficticio'

    def convenio(self,total='120',vencido=True):
        total=Decimal(total)
        cuotas=[{'fecha':str(timezone.localdate()),'monto':str(total/4)},
                {'fecha':str(timezone.localdate()+timedelta(days=20)),'monto':str(total*3/4)}]
        s=convenios.solicitar(usuario=self.secretaria,estudiante_id=self.estudiante.pk,
            obligaciones=self.ids,cuotas=cuotas,justificacion='Ensayo F92',clave=uuid.uuid4())
        d=dict(usuario=self.directora,solicitud_id=s.pk,obligaciones=self.ids,cuotas=cuotas,motivo='Autorización ficticia')
        _,firma=convenios.previsualizar(**d)
        c=convenios.resolver(**d,decision='APROBADA',revision=firma).convenio
        if vencido:CuotaConvenio.objects.filter(convenio=c,numero_cuota=1).update(fecha_vencimiento=timezone.localdate()-timedelta(days=1))
        return c

    def datos(self,c,**cambios):
        return dict(usuario=self.directora,convenio_id=c.pk,motivo=self.motivo,clave=self.clave)|cambios

    def declarar(self,c,**cambios):
        datos=self.datos(c,**cambios)
        previo=convenios.declarar_incumplimiento(**datos)
        if isinstance(previo,RevisionConvenio):return previo
        return convenios.declarar_incumplimiento(**datos,confirmar=True,revision=previo['revision'])

    def test_declara_audita_y_no_modifica_dinero(self):
        c=self.convenio();self.pagar(c,c.cuotas.first(),'5')
        tablas=[Obligacion,CuotaConvenio,Pago,DetallePago,AplicacionPagoCuota,MovimientoCaja,Beca,AplicacionBeca,CoberturaPadrinazgo]
        anteriores={m:list(m.objects.order_by('pk').values()) for m in tablas}
        r=self.declarar(c);c.refresh_from_db()
        self.assertEqual(c.estado,'INCUMPLIDO');self.assertFalse(solvente(self.estudiante))
        self.assertEqual(r.directora_id,self.directora.pk);self.assertIsNotNone(r.fecha)
        self.assertEqual(r.motivo,self.motivo);self.assertEqual(r.anteriores['convenio']['estado'],'ACTIVO')
        self.assertEqual(r.aplicados['transicion'],{'anterior':'ACTIVO','actual':'INCUMPLIDO'})
        self.assertEqual(r.aplicados['cuotas_vencidas'][0]['saldo'],'25.00')
        for m in tablas:self.assertEqual(list(m.objects.order_by('pk').values()),anteriores[m])

    def test_reintento_mismo_uuid_y_nuevo_uuid_no_repite(self):
        c=self.convenio();r=self.declarar(c)
        estado=ConvenioPago.objects.values().get(pk=c.pk)
        self.assertEqual(self.declarar(c).pk,r.pk)
        self.assertEqual(ConvenioPago.objects.values().get(pk=c.pk),estado)
        with self.assertRaises(ValidationError):self.declarar(c,clave=uuid.uuid4())
        self.assertEqual(RevisionConvenio.objects.count(),1)

    def test_uuid_reutilizado_con_motivo_actor_o_destino_distinto(self):
        c=self.convenio();self.declarar(c)
        otra=Usuario.objects.create_user('directora-f92','d92@example.test',None,rol='DIRECTORA')
        for cambios in ({'motivo':'Otro motivo'},{'usuario':otra}):
            with self.assertRaises(ValidationError):self.declarar(c,**cambios)
        # Otro destino histórico válido para comprobar ámbito del UUID.
        otro=ConvenioPago.objects.create(estudiante=self.estudiante,usuario_autoriza=self.directora,
            fecha_convenio=timezone.localdate(),monto_convenido=1,numero_cuotas=1,estado='ACTIVO')
        with self.assertRaises(ValidationError):self.declarar(otro)

    def test_solo_directora_activa_y_revalidacion_tras_preview(self):
        c=self.convenio()
        estudiante=Usuario.objects.create_user('alumno-f92','a92@example.test',None,rol='ESTUDIANTE')
        pastor=Usuario.objects.create_user('pastor-f92','p92@example.test',None,rol='PASTOR_PRINCIPAL')
        for actor in (self.secretaria,self.admin,self.docente,estudiante,pastor):
            with self.assertRaises(PermissionDenied):self.declarar(c,usuario=actor)
        p=convenios.declarar_incumplimiento(**self.datos(c))
        Usuario.objects.filter(pk=self.directora.pk).update(rol='ADMINISTRADOR')
        with self.assertRaises(PermissionDenied):convenios.declarar_incumplimiento(**self.datos(c),confirmar=True,revision=p['revision'])
        self.assertFalse(RevisionConvenio.objects.exists())

    def test_directora_inactiva_no_decide(self):
        c=self.convenio();Usuario.objects.filter(pk=self.directora.pk).update(estado_cuenta='INACTIVA')
        with self.assertRaises(PermissionDenied):self.declarar(c)

    def test_sin_cuotas_vencidas_no_declara_ni_hay_automatismo(self):
        c=self.convenio(vencido=False)
        with self.assertRaises(ValidationError):self.declarar(c)
        CuotaConvenio.objects.filter(convenio=c,numero_cuota=1).update(fecha_vencimiento=timezone.localdate()-timedelta(days=1))
        self.assertFalse(solvente(self.estudiante));c.refresh_from_db();self.assertEqual(c.estado,'ACTIVO')
        self.assertFalse(RevisionConvenio.objects.exists())

    def test_cuota_anulada_o_pagada_no_justifica_incumplimiento(self):
        c=self.convenio();q=c.cuotas.first()
        self.pagar(c,q,'30')
        with self.assertRaises(ValidationError):self.declarar(c)
        CuotaConvenio.objects.filter(pk=q.pk).update(estado='ANULADA')
        with self.assertRaises(ValidationError):self.declarar(c)

    def test_motivo_uuid_y_firma_obligatorios(self):
        c=self.convenio()
        for cambios in ({'motivo':''},{'motivo':'  '},{'motivo':'x'*4001},{'clave':'invalida'}):
            with self.assertRaises(ValidationError):self.declarar(c,**cambios)
        with self.assertRaises(ValidationError):convenios.declarar_incumplimiento(**self.datos(c),confirmar=True,revision='alterada')
        self.assertFalse(RevisionConvenio.objects.exists())

    def test_pago_o_fecha_posterior_invalida_confirmacion(self):
        c=self.convenio();datos=self.datos(c);p=convenios.declarar_incumplimiento(**datos)
        self.pagar(c,c.cuotas.first(),'1')
        with self.assertRaises(ValidationError):convenios.declarar_incumplimiento(**datos,confirmar=True,revision=p['revision'])
        p=convenios.declarar_incumplimiento(**datos)
        CuotaConvenio.objects.filter(convenio=c,numero_cuota=1).update(fecha_vencimiento=timezone.localdate()-timedelta(days=2))
        with self.assertRaises(ValidationError):convenios.declarar_incumplimiento(**datos,confirmar=True,revision=p['revision'])
        c.refresh_from_db();self.assertEqual(c.estado,'ACTIVO')

    def test_cancelado_y_cumplido_no_se_declaran(self):
        c=self.convenio()
        for estado in ('CANCELADO','CUMPLIDO'):
            ConvenioPago.objects.filter(pk=c.pk).update(estado=estado)
            with self.assertRaises(ValidationError):self.declarar(c)

    def test_rollback_si_falla_historial(self):
        c=self.convenio();antes=ConvenioPago.objects.values().get(pk=c.pk)
        p=convenios.declarar_incumplimiento(**self.datos(c))
        with patch.object(RevisionConvenio,'save',side_effect=DatabaseError('Fallo ficticio')):
            with self.assertRaises(DatabaseError):convenios.declarar_incumplimiento(**self.datos(c),confirmar=True,revision=p['revision'])
        self.assertEqual(ConvenioPago.objects.values().get(pk=c.pk),antes)
        self.assertFalse(RevisionConvenio.objects.exists())

    def test_beca_reconocida_y_obligaciones_se_conservan(self):
        s=becas.solicitar(usuario=self.secretaria,matricula_id=self.matricula.pk,porcentaje='50',
            conceptos=['MATRICULA','MENSUALIDAD'],alcance='AMBAS',justificacion='Ficticio',clave=uuid.uuid4())
        d=dict(usuario=self.directora,solicitud_id=s.pk,porcentaje='50',conceptos=['MATRICULA','MENSUALIDAD'],alcance='AMBAS',obligaciones=self.ids,observaciones='Ficticio')
        _,firma=becas.previsualizar(**d);becas.resolver(**d,decision='APROBADA',revision=firma)
        c=self.convenio(total='60');becas_antes=list(Beca.objects.values());aplicadas=list(AplicacionBeca.objects.values());obligaciones=list(Obligacion.objects.values())
        self.declarar(c)
        self.assertEqual(list(Beca.objects.values()),becas_antes);self.assertEqual(list(AplicacionBeca.objects.values()),aplicadas)
        self.assertEqual(list(Obligacion.objects.values()),obligaciones)

    def test_abonos_posteriores_solo_cumplimiento_total_elimina_estado(self):
        c=self.convenio();datos=self.datos(c);p=convenios.declarar_incumplimiento(**datos)
        r=convenios.declarar_incumplimiento(**datos,confirmar=True,revision=p['revision'])
        self.pagar(c,c.cuotas.first(),'1');c.refresh_from_db();self.assertEqual(c.estado,'INCUMPLIDO')
        self.pagar(c,c.cuotas.first(),'29');self.pagar(c,c.cuotas.last(),'90')
        c.refresh_from_db();self.assertEqual(c.estado,'CUMPLIDO');self.assertTrue(solvente(self.estudiante))
        self.assertEqual(convenios.declarar_incumplimiento(**datos,confirmar=True,revision=p['revision']).pk,r.pk)
        c.refresh_from_db();self.assertEqual(c.estado,'CUMPLIDO')

    def test_historial_inmutable_y_restriccion_fisica(self):
        c=self.convenio();r=self.declarar(c)
        with self.assertRaises(ValidationError):r.save()
        with self.assertRaises(ValidationError):r.delete()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():RevisionConvenio.objects.create(clave=uuid.uuid4(),convenio=c,directora=self.directora,
                accion='MODIFICACION',motivo='Ficticio',anteriores={},aplicados={})
        migration=importlib.import_module('financiero.migrations.0006_declaracion_incumplimiento').Migration
        self.assertEqual({op.model_name for op in migration.operations},{'revisionconvenio'})

    def test_http_get_post_reenvio_roles_csrf_e_historial(self):
        c=self.convenio();url=reverse('convenios_incumplimiento',args=[c.pk])
        self.client.force_login(self.directora)
        datos={'clave':str(self.clave),'motivo':self.motivo,'accion':'comparar'}
        self.assertEqual(self.client.get(url,datos).status_code,200);self.assertFalse(RevisionConvenio.objects.exists())
        r=self.client.post(url,datos);self.assertContains(r,'Revise antes de confirmar')
        datos.update(accion='confirmar',revision=r.context['form']['revision'].value())
        self.assertEqual(self.client.post(url,datos).status_code,302)
        self.assertEqual(self.client.post(url,datos).status_code,302);self.assertEqual(RevisionConvenio.objects.count(),1)
        self.assertContains(self.client.get(reverse('convenios_detalle',args=[c.pk])),self.motivo)
        for actor in (self.secretaria,self.admin,self.docente):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(url).status_code,403);self.assertEqual(self.client.post(url,datos).status_code,403)
        csrf=Client(enforce_csrf_checks=True);csrf.force_login(self.directora)
        self.assertEqual(csrf.post(url,datos).status_code,403)
        self.client.force_login(self.directora);self.assertEqual(self.client.put(url).status_code,405)
        self.assertEqual(self.client.get(reverse('convenios_incumplimiento',args=[9999999])).status_code,404)

    def test_http_enlace_solo_direccion_y_error_preserva_motivo(self):
        c=self.convenio();url=reverse('convenios_incumplimiento',args=[c.pk]);detalle=reverse('convenios_detalle',args=[c.pk])
        for actor in (self.secretaria,self.admin):
            self.client.force_login(actor);self.assertNotContains(self.client.get(detalle),url)
        self.client.force_login(self.directora);self.assertContains(self.client.get(detalle),url)
        datos={'clave':str(self.clave),'motivo':self.motivo,'accion':'confirmar','revision':'invalida'}
        self.assertContains(self.client.post(url,datos),self.motivo)
        c.refresh_from_db();self.assertEqual(c.estado,'ACTIVO')
