"""Regresión de la estructura financiera y del cierre explícito de ciclo IV."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from academico.flujo import matricular
from academico.models import AntecedenteAcademico, CicloAcademico, Curso, InscripcionCurso, Materia
from academico import test_flujo
from core.models import EventoAuditoria
from .calendario import guardar, leer, meses_semestre, validar
from .graduacion import emitir, tarifa_graduacion
from .models import ConceptoCobro, DerechoGraduacion, Obligacion, ReferenciaConcepto, Tarifa
from .consultas import cuenta


@override_settings(FINANCIERO_CALENDARIO_BACKEND="sqlite")
class FinanzasF102C4Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Base = test_flujo.FlujoAcademicoTests
        Base.setUpTestData()
        cls.ciclo, cls.directora, cls.secretaria, cls.estudiante = (
            Base.ciclo, Base.directora, Base.secretaria, Base.estudiante,
        )
        for clave, nombre, importe in (
            ('MATRICULA', 'MATRICULA', 5),
            ('MENSUALIDAD', 'MENSUALIDAD', 10),
            ('GRADUACION', 'DERECHOS DE GRADUACIÓN', 50),
        ):
            concepto, _ = ConceptoCobro.objects.get_or_create(nombre=nombre, defaults={'estado': 'ACTIVO'})
            ReferenciaConcepto.objects.get_or_create(clave=clave, defaults={'concepto': concepto})
            Tarifa.objects.create(concepto=concepto, importe=importe, vigencia=date(2026, 1, 2),
                                  responsable=cls.directora, motivo='Tarifa de prueba')

    def confirmar_trayectoria_previa(self):
        from core.tiempo import ahora

        registros = []
        for ciclo in (1, 2, 3):
            for indice in range(6):
                materia = Materia.objects.create(
                    codigo_materia=f'PR-{ciclo}-{indice}', nombre=f'Materia previa {ciclo}-{indice}',
                    estado='ACTIVA', numero_ciclo_formativo=ciclo,
                )
                registros.append(AntecedenteAcademico.objects.create(
                    materia=materia, estudiante=self.estudiante, ciclo_original=ciclo,
                    periodo_original='Trayectoria ficticia', modalidad='RECONOCIDO', resultado='APROBADA',
                    motivo_reconocimiento='Certificación de prueba', referencia='Acta ficticia',
                    estado='VALIDADO', registrado_por=self.secretaria, registrado_el=ahora(),
                    revisado_por=self.directora, revisado_el=ahora(),
                ))
        return registros

    def configurar(self, semestre):
        inicio = date(2026, semestre, 4 if semestre == 1 else 10)
        fin = date(2026, 6, 3) if semestre == 1 else date(2026, 12, 16)
        CicloAcademico.objects.filter(pk=self.ciclo.pk).update(fecha_inicio=inicio, fecha_fin=fin, numero_ciclo=4)
        Curso.objects.filter(ciclo=self.ciclo).update(fecha_inicio=inicio, fecha_fin=fin)
        self.ciclo.refresh_from_db()
        Materia.objects.filter(cursos__ciclo=self.ciclo).update(numero_ciclo_formativo=4)
        self.trayectoria_previa = self.confirmar_trayectoria_previa()
        datos = {
            'version': 3, 'semestre': semestre, 'emision': str(inicio), 'matricula': str(inicio),
            'concepto_matricula': ReferenciaConcepto.objects.get(clave='MATRICULA').concepto_id,
            'concepto_mensualidad': ReferenciaConcepto.objects.get(clave='MENSUALIDAD').concepto_id,
            'meses': meses_semestre(2026, semestre),
        }
        guardar(self.ciclo, datos)
        return matricular(estudiante=self.estudiante, ciclo=self.ciclo, numero_matricula='F102C4-1',
                          fecha_matricula=inicio)[0]

    def test_enero_y_proteccion_de_calendario(self):
        matricula = self.configurar(1)
        registros = list(matricula.obligaciones.order_by('pk').values_list('fecha_vencimiento', 'monto_original'))
        self.assertEqual(registros, [(date(2026, 1, 4), 5), *[(date(2026, mes, 15), 10) for mes in range(1, 6)]])
        with self.assertRaisesMessage(ValidationError, 'ya tiene matrículas'):
            guardar(self.ciclo, leer(self.ciclo))
        self.assertEqual(cuenta(self.estudiante)['saldo_total'], 55)

    def test_v2_conserva_formato_y_bloquea_altas(self):
        datos = leer(self.ciclo) | {'version': 2, 'meses': [f'2026-{mes:02}' for mes in range(1, 7)]}
        guardar(self.ciclo, datos)
        self.assertEqual(len(validar(self.ciclo, leer(self.ciclo))[2]), 6)
        with self.assertRaisesMessage(ValidationError, 'calendario histórico'):
            validar(self.ciclo, leer(self.ciclo), para_emision=True)

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 17))
    def test_agosto_graduacion_cobro_y_reintento_desde_otro_ciclo_iv(self, reloj):
        matricula = self.configurar(8)
        self.assertEqual(list(matricula.obligaciones.order_by('pk').values_list('fecha_vencimiento', flat=True)),
                         [date(2026, 8, 10), *[date(2026, mes, 15) for mes in range(8, 13)]])
        self.assertEqual(matricula.obligaciones.count(), 6)
        url = reverse('finanzas_graduacion', args=[self.estudiante.pk])
        datos = {'matricula': matricula.pk}
        self.client.force_login(self.secretaria)
        self.assertEqual(self.client.post(url, datos).status_code, 403)
        self.client.force_login(self.directora)
        vista = self.client.post(url, datos)
        self.assertContains(vista, 'USD 50.00')
        self.assertContains(self.client.post(url, datos | {'firma': vista.context['form'].firma}),
                            'resultados cerrados')
        self.assertFalse(DerechoGraduacion.objects.exists())
        Curso.objects.filter(ciclo=self.ciclo).update(estado='FINALIZADO')
        InscripcionCurso.objects.filter(matricula=matricula).update(
            estado='APROBADA', fecha_cierre=date(2026, 12, 16), motivo_cierre='Cierre ficticio',
        )
        registro = self.trayectoria_previa[-1]
        AntecedenteAcademico.objects.filter(pk=registro.pk).update(estado='PENDIENTE')
        vista = self.client.post(url, datos)
        self.assertContains(self.client.post(url, datos | {'firma': vista.context['form'].firma}),
                            'Faltan materias aprobadas y validadas del ciclo 3')
        AntecedenteAcademico.objects.filter(pk=registro.pk).update(estado='VALIDADO')
        vista = self.client.post(url, datos)
        self.assertEqual(self.client.post(url, datos | {'firma': vista.context['form'].firma}).status_code, 302)
        derecho = DerechoGraduacion.objects.get(estudiante=self.estudiante)
        self.assertEqual(derecho.obligacion.monto_original, Decimal('50.00'))
        self.assertEqual(cuenta(self.estudiante)['saldo_total'], Decimal('105.00'))
        self.assertTrue(EventoAuditoria.objects.filter(entidad='Derechos de graduación').exists())
        repeticion = CicloAcademico.objects.create(nombre='Repetición', numero_ciclo=4, anio=2027,
                                                  fecha_inicio=date(2027, 1, 4), fecha_fin=date(2027, 6, 6))
        otra = self.estudiante.matriculas.create(ciclo=repeticion, numero_matricula='F102C4-2',
                                                estado='ACTIVA', fecha_matricula=repeticion.fecha_inicio)
        tarifa = tarifa_graduacion(reloj.return_value)
        misma, creada = emitir(self.directora, otra, tarifa_revisada=tarifa.pk, fecha_revisada=reloj.return_value)
        self.assertFalse(creada)
        self.assertEqual(misma.pk, derecho.obligacion_id)
        self.assertEqual(Obligacion.objects.filter(concepto=tarifa.concepto).count(), 1)

    def test_lote_atomico_preserva_ciclo_con_operaciones(self):
        from financiero.models import CalendarioFinanciero
        matricula = self.configurar(8)
        libre = CicloAcademico.objects.create(
            nombre='Ciclo libre', numero_ciclo=3, anio=self.ciclo.anio,
            fecha_inicio=self.ciclo.fecha_inicio, fecha_fin=self.ciclo.fecha_fin,
        )
        self.client.force_login(self.directora)
        url = reverse('finanzas_calendario')
        datos = {'ciclo': libre.pk, 'adicionales': [self.ciclo.pk], 'anio': libre.anio,
                 'semestre': 8, 'dia_mensual': 16}
        antes = leer(self.ciclo)
        vista = self.client.post(url, datos)
        confirmacion = self.client.post(url, datos | {'firma': vista.context['form'].firma})
        self.assertContains(confirmacion, 'ya tiene matrículas')
        self.assertFalse(CalendarioFinanciero.objects.filter(ciclo=libre).exists())
        self.assertEqual(leer(self.ciclo), antes)
        self.assertEqual(matricula.obligaciones.count(), 6)

    def test_lote_publica_mismo_calendario_en_dos_ciclos(self):
        otro = CicloAcademico.objects.create(
            nombre='Segundo ciclo', numero_ciclo=2, anio=self.ciclo.anio,
            fecha_inicio=self.ciclo.fecha_inicio, fecha_fin=self.ciclo.fecha_fin,
        )
        self.client.force_login(self.directora)
        url = reverse('finanzas_calendario')
        datos = {'ciclo': self.ciclo.pk, 'adicionales': [otro.pk], 'anio': otro.anio,
                 'semestre': 1, 'dia_mensual': 15}
        vista = self.client.post(url, datos)
        self.assertEqual(self.client.post(url, datos | {'firma': vista.context['form'].firma}).status_code, 302)
        self.assertEqual(leer(self.ciclo), leer(otro))

    @patch('django.utils.timezone.localdate', return_value=date(2026, 1, 2))
    def test_direccion_puede_programar_emision_anticipada_prospectiva(self, reloj):
        CicloAcademico.objects.filter(pk=self.ciclo.pk).update(fecha_inicio=date(2026, 1, 4))
        self.client.force_login(self.directora)
        url = reverse('finanzas_calendario')
        datos = {'ciclo': self.ciclo.pk, 'anio': self.ciclo.anio, 'semestre': 1, 'dia_mensual': 15}
        self.assertContains(self.client.post(url, datos | {'emision': '2026-01-01'}), 'emisión especial debe')
        self.assertContains(self.client.post(url, datos | {'emision': '2026-01-05'}), 'emisión especial debe')
        datos['emision'] = '2026-01-03'
        vista = self.client.post(url, datos)
        self.assertEqual(vista.context['form'].total, 55)
        self.assertEqual(self.client.post(url, datos | {'firma': vista.context['form'].firma}).status_code, 302)
        self.ciclo.refresh_from_db()
        reloj.return_value = date(2026, 1, 5)
        self.assertEqual(leer(self.ciclo)['emision'], '2026-01-03')
        self.assertEqual(leer(self.ciclo)['matricula'], '2026-01-04')

    def test_administracion_no_extiende_dia_especial_a_otro_ciclo(self):
        from core.models import Usuario
        from financiero.models import CalendarioFinanciero

        guardar(self.ciclo, leer(self.ciclo) | {'dia_mensual': 18})
        otro = CicloAcademico.objects.create(
            nombre='Ciclo sin autorización de fecha', numero_ciclo=2, anio=self.ciclo.anio,
            fecha_inicio=self.ciclo.fecha_inicio, fecha_fin=self.ciclo.fecha_fin,
        )
        admin = Usuario.objects.create_user('administracion-f102c4', 'admin@example.test', rol='ADMINISTRADOR')
        self.client.force_login(admin)
        url = reverse('finanzas_calendario')
        datos = {'ciclo': self.ciclo.pk, 'adicionales': [otro.pk], 'anio': otro.anio, 'semestre': 1}
        vista = self.client.post(url, datos)
        self.assertContains(self.client.post(url, datos | {'firma': vista.context['form'].firma}),
                            'Solo Dirección puede cambiar el día mensual')
        self.assertEqual(leer(self.ciclo)['dia_mensual'], 18)
        self.assertFalse(CalendarioFinanciero.objects.filter(ciclo=otro).exists())
