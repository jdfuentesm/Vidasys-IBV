from datetime import date, datetime, timezone

from django.conf import settings
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from core.models import EventoAuditoria, RelojDemo, Usuario
from core.tiempo import ahora, fecha_local, usar_instante
from financiero.calendario import guardar, leer, meses_semestre
from . import test_flujo
from .flujo import matricular
from .identificacion import reservar_numero_matricula
from .models import CicloAcademico, Matricula


class OperacionF102C6(TestCase):
    @classmethod
    def setUpTestData(cls):
        base = test_flujo.FlujoAcademicoTests
        base.setUpTestData()
        cls.ciclo, cls.estudiante, cls.secretaria = base.ciclo, base.estudiante, base.secretaria
        cls.base_calendario = leer(cls.ciclo)

    def ciclo_nuevo(self, anio, mes, numero):
        inicio = date(anio, mes, 1)
        ciclo = CicloAcademico.objects.create(nombre='Ensayo', numero_ciclo=numero, anio=anio,
            fecha_inicio=inicio, fecha_fin=date(anio, 12 if mes == 8 else 6, 25), estado='ACTIVO')
        guardar(ciclo, self.base_calendario | {'semestre': mes, 'emision': str(inicio),
            'matricula': str(inicio), 'meses': meses_semestre(anio, mes)})
        return ciclo

    def test_numeracion_por_semestre_y_recuperacion_del_maximo(self):
        otro = self.ciclo_nuevo(2026, 1, 2)
        Matricula.objects.create(estudiante=self.estudiante, ciclo=self.ciclo,
            numero_matricula='MAT-2026-01-9999', fecha_matricula=self.ciclo.fecha_inicio, estado='ACTIVA')
        self.assertEqual(reservar_numero_matricula(otro), 'MAT-2026-01-10000')
        self.assertEqual(reservar_numero_matricula(self.ciclo), 'MAT-2026-01-10001')
        self.assertEqual(reservar_numero_matricula(self.ciclo_nuevo(2026, 8, 3)), 'MAT-2026-02-0001')
        self.assertEqual(reservar_numero_matricula(self.ciclo_nuevo(2027, 1, 4)), 'MAT-2027-01-0001')

    def test_ficha_reutiliza_matricula_conserva_importes_y_es_privada(self):
        datos = dict(estudiante=self.estudiante, ciclo=self.ciclo, fecha_matricula=self.ciclo.fecha_inicio)
        matricula = matricular(**datos)[0]
        self.assertEqual(matricula.numero_matricula, 'MAT-2026-01-0001')
        self.assertEqual(matricular(**datos)[0].pk, matricula.pk)
        url = reverse('ficha_matricula', args=[matricula.pk])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.secretaria)
        ficha = self.client.get(url)
        self.assertContains(ficha, matricula.numero_matricula)
        self.assertContains(ficha, self.estudiante.codigo_estudiante)
        self.assertContains(ficha, 'Sin fotografía registrada')
        self.assertContains(ficha, 'USD 120.00')
        self.assertEqual(ficha['Cache-Control'], 'private, no-store')
        self.client.force_login(test_flujo.FlujoAcademicoTests.docente)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_tiempo_operativo_separado_del_tiempo_tecnico(self):
        instante = datetime(2029, 1, 2, 15, tzinfo=timezone.utc)
        from django.utils import timezone as django_tz
        with usar_instante(instante):
            self.assertEqual(ahora(), instante)
            self.assertEqual(fecha_local(), date(2029, 1, 2))
            self.assertNotEqual(django_tz.now(), instante)
        self.assertNotEqual(ahora(), instante)

    def test_reloj_compartido_no_admite_retroceso_con_operaciones(self):
        admin = Usuario.objects.create_user('admin-reloj', 'admin@example.test', rol='ADMINISTRADOR')
        with override_settings(
            SETTINGS_MODULE="demo_institucional.settings_local", RELOJ_DEMO=True, ROOT_URLCONF='demo_institucional.urls',
            MIDDLEWARE=[*settings.MIDDLEWARE, 'demo_institucional.reloj.RelojInstitucional'],
        ):
            url = reverse('demo_reloj')
            self.client.force_login(self.secretaria)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.client.force_login(admin)
            sin_csrf = Client(enforce_csrf_checks=True)
            sin_csrf.force_login(admin)
            self.assertEqual(sin_csrf.post(url, {'accion': 'dia', 'revision': 0, 'confirmar': 'on'}).status_code, 403)
            self.assertEqual(self.client.post(url, {
                'accion': 'fecha', 'destino': '2029-01-02T09:00', 'revision': 0, 'confirmar': 'on',
            }).status_code, 302)
            self.assertContains(self.client.post(url, {
                'accion': 'fecha', 'destino': '2027-01-01T09:00', 'revision': 1, 'confirmar': 'on',
            }), 'solo puede avanzar')
            self.assertEqual(self.client.post(url, {
                'accion': 'semana', 'revision': 1, 'confirmar': 'on',
            }).status_code, 302)
            self.assertEqual(RelojDemo.objects.get().instante.date(), date(2029, 1, 9))
            self.client.force_login(self.secretaria)
            self.assertContains(self.client.get(reverse('estudiante_nuevo')), '2029-01-09')
            eventos = EventoAuditoria.objects.filter(entidad='Reloj DEMO').order_by('pk')
            self.assertEqual(eventos.count(), 2)
            self.assertNotEqual(eventos.last().fecha, RelojDemo.objects.get().instante)
            self.assertIn('2029-01-09', eventos.last().despues['fecha_simulada'])
        self.assertEqual(self.client.get('/capacitacion/tiempo/').status_code, 404)
