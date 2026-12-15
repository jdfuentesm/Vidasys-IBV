import csv
from argparse import ArgumentTypeError
from collections import Counter
from contextlib import nullcontext
from io import StringIO
from unittest.mock import MagicMock

from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from academico.models import CicloAcademico, Curso, Maestro, Materia
from core.models import Usuario
from iniciar_demo_institucional import ip_lan

from .catalogo import DOCENTES, MATERIAS, PERSONAL
from .destino_pg import BASE, ROL, validar_configuracion, verificar_identidad_pg
from .presentacion import TITULO


class DestinoTests(SimpleTestCase):
    def setUp(self):
        self.entorno = {
            'DB_NAME': BASE, 'DB_USER': ROL, 'DB_HOST': 'capacitacion.example.test',
            'F10_DB_HOST_AUTORIZADO': 'capacitacion.example.test',
            'F10_IDENTIDAD_DESTINO': 'a' * 43,
        }

    def test_exige_identidad_explicita_y_no_admite_redireccion(self):
        host, digest = validar_configuracion(self.entorno)
        self.assertEqual(host, self.entorno['DB_HOST'])
        self.assertEqual(len(digest), 64)
        for cambios in ({'DB_NAME': 'gestion_ibv'}, {'DB_USER': 'postgres'},
                        {'DB_HOST': 'institucional.example.test'}, {'PGHOSTADDR': '127.0.0.1'},
                        {'F10_IDENTIDAD_DESTINO': ''}):
            with self.subTest(cambios=cambios), self.assertRaises(ImproperlyConfigured):
                validar_configuracion(self.entorno | cambios)

    def test_exige_tls_pg17_marcador_de_solo_lectura_y_rol_exclusivo(self):
        host, digest = validar_configuracion(self.entorno)
        conexion = MagicMock(vendor='postgresql', alias='default', wrap_database_errors=nullcontext())
        opciones = {'host': host, 'sslmode': 'verify-full', 'dbname': BASE, 'user': ROL}
        conexion.connection.get_dsn_parameters.return_value = opciones
        conexion.connection.info.ssl_in_use = True
        cursor = conexion.connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (False, False, False)
        fila = (BASE, ROL, ROL, 170012, False, False, False, digest)
        cursor.fetchall.return_value = [fila]
        verificar_identidad_pg(conexion, host, digest)
        for indice, valor in [(2, 'postgres'), (3, 160012), (4, True),
                              (5, True), (6, True), (7, 'b' * 64)]:
            with self.subTest(indice=indice), self.assertRaises(ImproperlyConfigured):
                valores = list(fila)
                valores[indice] = valor
                cursor.fetchall.return_value = [tuple(valores)]
                verificar_identidad_pg(conexion, host, digest)
        for cambios in ({'sslmode': 'require'}, {'hostaddr': '127.0.0.1'}):
            with self.subTest(cambios=cambios), self.assertRaises(ImproperlyConfigured):
                conexion.connection.get_dsn_parameters.return_value = opciones | cambios
                verificar_identidad_pg(conexion, host, digest)
        self.assertTrue(conexion.close.called)

    def test_lan_solo_admite_ipv4_privada_explicita(self):
        self.assertEqual(ip_lan('192.168.1.25'), '192.168.1.25')
        for ip in ('0.0.0.0', '127.0.0.1', '8.8.8.8', '::1', 'equipo.local'):
            with self.subTest(ip=ip), self.assertRaises(ArgumentTypeError):
                ip_lan(ip)

    def test_catalogo_tiene_seis_materias_por_ciclo_y_referencias_validas(self):
        self.assertEqual(len({codigo for codigo, *_ in MATERIAS}), 24)
        self.assertEqual(Counter(ciclo for _, _, _, ciclo in MATERIAS), {i: 6 for i in range(1, 5)})
        self.assertTrue({docente for _, _, docente, _ in MATERIAS} <= set(DOCENTES))
        self.assertEqual(len([cuenta for cuenta, rol in PERSONAL if rol == 'SECRETARIA']), 2)


@override_settings(
    ROOT_URLCONF='demo_institucional.urls',
    TEMPLATES=[config | {'OPTIONS': config['OPTIONS'] | {'context_processors': [
        *[procesador for procesador in config['OPTIONS']['context_processors']
          if not procesador.startswith('demo_institucional.')],
        'demo_institucional.presentacion.contexto_demo',
    ]}} for config in settings.TEMPLATES],
    MIDDLEWARE=[middleware for middleware in settings.MIDDLEWARE
                if not middleware.startswith('demo_institucional.')]+[
                    'demo_institucional.presentacion.IdentificarExportacionDemo',
                ],
)
class InterfazDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.directora = Usuario.objects.create_user('direccion-prueba', 'd@example.test', rol='DIRECTORA',
                                                    debe_cambiar_password=False)
        cls.actor_docente = Usuario.objects.create_user('docente-prueba', 'm@example.test', rol='MAESTRO',
                                                        debe_cambiar_password=False)
        cls.maestro = Maestro.objects.create(usuario=cls.actor_docente, nombres='Persona', apellidos='Ficticia',
                                             estado='ACTIVO', pais='SV')

    def test_login_sin_nomina_publica_y_franja_ausente_en_perfil_normal(self):
        self.assertContains(self.client.get(reverse('login')), TITULO)
        with override_settings(TEMPLATES=[
            config | {'OPTIONS': config['OPTIONS'] | {'context_processors': [
                procesador for procesador in config['OPTIONS']['context_processors']
                if not procesador.startswith('demo_institucional.')
            ]}} for config in settings.TEMPLATES
        ]):
            self.assertNotContains(self.client.get(reverse('login')), TITULO)

    def test_directora_programa_un_ciclo_sin_clasificacion_fija(self):
        enlace = reverse('demo_programacion')
        self.client.force_login(self.actor_docente)
        self.assertEqual(self.client.get(enlace).status_code, 403)
        self.client.force_login(self.directora)
        self.assertContains(self.client.get(enlace), TITULO)
        self.assertEqual(self.client.post(enlace, {
            'accion': 'ciclo', 'ciclo-nombre': 'Ciclo de prueba', 'ciclo-numero_ciclo': 2,
            'ciclo-anio': 2028, 'ciclo-fecha_inicio': '2028-01-01',
            'ciclo-fecha_fin': '2028-06-30', 'ciclo-estado': 'INACTIVO',
        }).status_code, 302)
        ciclo = CicloAcademico.objects.get()
        self.assertEqual(self.client.post(enlace, {
            'accion': 'estado', 'ciclo': ciclo.pk, 'estado': 'ACTIVO',
        }).status_code, 302)
        ciclo.refresh_from_db()
        self.assertEqual(ciclo.estado, 'ACTIVO')
        materia = Materia.objects.create(codigo_materia='A', nombre='A', numero_ciclo_formativo=2, estado='ACTIVA')
        otra = Materia.objects.create(codigo_materia='B', nombre='B', numero_ciclo_formativo=4, estado='ACTIVA')
        datos = {'accion': 'curso', 'curso-ciclo': ciclo.pk, 'curso-maestro': self.maestro.pk,
                 'curso-fecha_inicio': '2028-01-01', 'curso-fecha_fin': '2028-06-30',
                 'curso-modalidad': 'PRESENCIAL', 'curso-horario': 'Jueves 09:00'}
        self.assertEqual(self.client.post(enlace, datos | {'curso-materia': otra.pk}).status_code, 302)
        self.assertEqual(Curso.objects.get().estado, 'PROGRAMADO')
        self.assertEqual(Curso.objects.get().materia_id, otra.pk)
        self.assertEqual(LogEntry.objects.filter(user=self.directora).count(), 3)
        self.client.post(enlace, {'accion': 'estado', 'ciclo': ciclo.pk, 'estado': 'INACTIVO'})
        ciclo.refresh_from_db()
        self.assertEqual(ciclo.estado, 'ACTIVO')

    def test_exportacion_y_version_imprimible_identificadas(self):
        self.client.force_login(self.directora)
        direccion = reverse('finanzas_reporte', args=['resultados'])
        csv_response = self.client.get(direccion, {'formato': 'csv'})
        self.assertEqual(csv_response.status_code, 200)
        filas = csv.reader(StringIO(csv_response.content.decode('utf-8-sig')))
        self.assertEqual(next(filas)[0], TITULO)
        self.assertContains(self.client.get(direccion, {'formato': 'imprimir'}), TITULO)
