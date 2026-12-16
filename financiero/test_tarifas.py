"""F10.2C.1. Todos los importes y fechas de cambio son sintéticos."""
from datetime import date
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from academico.flujo import matricular
from academico.models import CicloAcademico, Curso, Matricula
from core.models import Usuario
from . import tests as base
from .calendario import guardar
from .consultas import cuenta, solvente
from .models import ConceptoCobro, DetallePago, Pago, Tarifa, TarifaAplicada
from .tarifas import programar, resolver


class TarifasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        base.FinancieroTests.setUpTestData()
        datos = base.FinancieroTests
        cls.directora, cls.admin = datos.directora, datos.admin
        cls.secretaria, cls.estudiante = datos.secretaria, datos.estudiante
        cls.origen = datos.ciclo
        cls.conceptos = list(ConceptoCobro.objects.order_by('nombre'))

    def periodo(self, anio):
        inicio = date(anio, 1, 1)
        fin = date(anio, 6, 30)
        ciclo = CicloAcademico.objects.create(nombre=str(anio), numero_ciclo=1,
            anio=anio, fecha_inicio=inicio, fecha_fin=fin, estado='ACTIVO')
        for curso in Curso.objects.filter(ciclo=self.origen):
            Curso.objects.create(ciclo=ciclo, materia=curso.materia, maestro=curso.maestro,
                fecha_inicio=inicio, fecha_fin=fin, modalidad='PRESENCIAL', estado='ACTIVO')
        from academico.planes import confirmar
        confirmar(actor=self.directora, ciclo_id=ciclo.pk)
        guardar(ciclo, dict(version=3, semestre=1, emision=str(inicio), matricula=str(inicio),
            meses=[f'{anio}-{n:02}' for n in range(1, 6)],
            concepto_matricula=self.conceptos[0].pk, concepto_mensualidad=self.conceptos[1].pk))
        return dict(ciclo=ciclo, estudiante=self.estudiante, numero_matricula=f'M-{anio}',
                    fecha_matricula=inicio)

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 1))
    def test_cambio_preserva_recibo_saldos_y_pendientes(self, reloj):
        for concepto, importe in zip(self.conceptos, [5, 10]):
            programar(self.directora, concepto, importe, date(2027, 1, 1), 'Inicial de prueba')
        datos = self.periodo(2027)
        anterior = matricular(**datos)[0]
        self.assertEqual(cuenta(self.estudiante)['saldo_total'], 55)
        base.FinancieroTests.pagar(self, anterior.obligaciones.order_by('pk').first(), '5')
        def historial():
            return [list(q.order_by('pk').values()) for q in
                    (anterior.obligaciones, Pago.objects, DetallePago.objects)]
        antes = historial()
        for concepto, importe in zip(self.conceptos, [15, 12]):
            programar(self.directora, concepto, importe, date(2028, 1, 1), 'Solo prueba')
        self.assertFalse(matricular(**datos)[2])
        nueva = matricular(**self.periodo(2028))[0]
        self.assertEqual(list(nueva.obligaciones.order_by('pk').values_list('monto_original', flat=True)),
                         [15, 12, 12, 12, 12, 12])
        self.assertEqual(historial(), antes)
        self.assertEqual(TarifaAplicada.objects.count(), 12)
        self.assertEqual(cuenta(self.estudiante)['saldo_total'], 125)
        self.assertTrue(solvente(self.estudiante))
        reloj.return_value = date(2027, 2, 11)
        self.assertFalse(solvente(self.estudiante))

    def test_sin_vigencia_no_hay_alta_parcial(self):
        with self.assertRaisesMessage(ValidationError, 'Falta tarifa'):
            matricular(**self.periodo(2025))
        self.assertFalse(Matricula.objects.exists())

    def test_permisos_y_revision(self):
        otra = Usuario.objects.create_user('segunda', 'segunda@example.test', 'prueba', rol='SECRETARIA')
        url = reverse('finanzas_tarifas')
        datos = dict(concepto=self.conceptos[0].pk, importe='10.00', vigencia='2099-01-01', motivo='Prueba')
        for usuario in (self.secretaria, otra, self.admin):
            self.client.force_login(usuario)
            self.assertNotContains(self.client.get(url), 'Programar tarifa')
            self.assertEqual(self.client.post(url, datos).status_code, 403)
            if usuario.rol == 'SECRETARIA':
                for ruta in ('finanzas_calendario', 'finanzas_concepto'):
                    self.assertEqual(self.client.post(reverse(ruta), {}).status_code, 403)
        self.client.force_login(self.directora)
        firma = self.client.post(url, datos).context['form'].firma
        self.assertContains(self.client.post(url, dict(datos, firma=firma, importe='11')), 'modificada')
        self.assertEqual(self.client.post(url, dict(datos, firma=firma)).status_code, 302)
        self.client.post(url, dict(datos, firma=firma))
        self.assertEqual(Tarifa.objects.filter(vigencia=datos['vigencia']).count(), 1)

    def test_proteccion(self):
        concepto = self.conceptos[0]
        for importe, fecha in [(0, date(2099, 1, 1)), (-1, date(2099, 1, 1)), (10, date(2000, 1, 1))]:
            with self.assertRaises(ValidationError):
                programar(self.directora, concepto, importe, fecha, 'Prueba')
        tarifa = resolver([concepto], date(2026, 1, 1))[concepto.pk]
        with self.assertRaises(ValidationError):
            tarifa.delete()
        with self.assertRaises(ValidationError):
            tarifa.save()
