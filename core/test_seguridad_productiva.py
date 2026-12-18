"""F9.5: configuración sin conexiones externas, CSRF y limitación entre workers."""
import concurrent.futures
import json
import logging
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from unittest.mock import patch
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.http import HttpResponse
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings
from core.health import healthz
from core.models import Usuario
from core.seguridad import LimiteLoginMiddleware, RegistroSeguro, RespuestaPrivadaMiddleware, reservar_intento

RAIZ = Path(__file__).resolve().parents[1]


class ConfiguracionProductivaTests(SimpleTestCase):
    def test_instaladores_e_inspeccion_no_aceptan_sqlite_ni_perfil_ordinario(self):
        from core.instalacion_pg import instalar_vacio
        from core.management.commands.auditar_destino_pg import inspeccionar
        with self.assertRaises(CommandError): instalar_vacio()
        with self.assertRaises(CommandError): inspeccionar()
        with self.assertRaises(CommandError):
            call_command('preparar_instalacion_pg',base_esperada='otra',confirmar_base_nueva=True)

    def proceso(self, cambios=None, codigo=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('DB_', 'VIDASYS_', 'DJANGO_', 'SECRET_', 'ENSAYO_'))}
        env.update(SECRET_KEY=secrets.token_urlsafe(64), ALLOWED_HOSTS='vidasys.example.org',
            CSRF_TRUSTED_ORIGINS='https://vidasys.example.org', DB_NAME='inexistente', DB_USER='web',
            DB_PASSWORD=secrets.token_urlsafe(32), DB_HOST='no-conectar.invalid', DB_PORT='5432',
            DJANGO_SETTINGS_MODULE='config.settings_production', PYTHONDONTWRITEBYTECODE='1')
        env.update(cambios or {})
        args = [sys.executable, '-B', '-c', codigo] if codigo else [sys.executable, '-B', 'manage.py', 'check', '--deploy', '--fail-level', 'WARNING']
        return subprocess.run(args, cwd=RAIZ, env=env, capture_output=True, text=True, timeout=30)

    def test_check_deploy_sin_base_ni_advertencias(self):
        r = self.proceso()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('no issues', r.stdout)

    def test_configuracion_tls_timezone_cookies_y_password(self):
        r = self.proceso(codigo="from django.conf import settings as s; import json; print(json.dumps([s.DEBUG,s.TIME_ZONE,s.DATABASES['default']['OPTIONS']['sslmode'],s.SESSION_COOKIE_SECURE,s.CSRF_COOKIE_SECURE,s.X_FRAME_OPTIONS,s.AUTH_PASSWORD_VALIDATORS[1]['OPTIONS']['min_length'],s.FINANCIERO_CALENDARIO_BACKEND]))")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [False,'America/El_Salvador','verify-full',True,True,'DENY',12,'postgresql'])

    def test_rechaza_configuracion_insegura(self):
        for cambio in ({'SECRET_KEY':''}, {'DB_PASSWORD':''}, {'ALLOWED_HOSTS':'*'},
            {'ALLOWED_HOSTS':'.example.org'}, {'CSRF_TRUSTED_ORIGINS':'http://vidasys.example.org'},
            {'DB_SSLMODE':'require'}, {'DB_SSLMODE':'disable'}, {'VIDASYS_DEMO':'1'}, {'RELOJ_DEMO':'1'},
            {'FINANCIERO_CALENDARIO_BACKEND':'archivo'}):
            with self.subTest(cambio=cambio):
                r=self.proceso(cambio);self.assertNotEqual(r.returncode,0)
                self.assertIn('ImproperlyConfigured',r.stderr)

    def test_perfil_web_no_ejecuta_migraciones_runserver_o_simulacion(self):
        for comando in ('migrate','flush','test','runserver','sembrar_demo_pg','preparar_demo_pg'):
            r = self.proceso(codigo=f"import sys;sys.argv=['manage.py','{comando}'];from django.conf import settings; print(settings.DEBUG)")
            self.assertNotEqual(r.returncode,0)

    def test_guardia_demo_migrate_permanece(self):
        r = self.proceso({'DJANGO_SETTINGS_MODULE':'config.settings_demo_pg','VIDASYS_DEMO':'1','DB_NAME':'vidasys_demo'},
            "import sys;sys.argv=['manage.py','migrate'];from django.conf import settings;print(settings.DEBUG)")
        self.assertNotEqual(r.returncode,0)
        self.assertIn('No use migrate',r.stderr)

    def test_gunicorn_no_registra_url_ip_query_ni_cookies(self):
        valores={};exec((RAIZ/'deploy/gunicorn.conf.py').read_text(),valores)
        self.assertEqual(valores['access_log_format'],'%(m)s %(s)s %(L)s')
        self.assertEqual(valores['logconfig_dict']['handlers']['seguro']['filters'],['sin_datos'])


class LimiteAccesoTests(SimpleTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='vidasys-rate-test-')
        self.addCleanup(self.tmp.cleanup)
        self.override=override_settings(LOGIN_RATE_DIRECTORY=self.tmp.name,LOGIN_RATE_WINDOW=300,
            LOGIN_RATE_IP_LIMIT=5,LOGIN_RATE_ACCOUNT_LIMIT=3)
        self.override.enable();self.addCleanup(self.override.disable)

    def test_limite_cuenta_y_expiracion_sin_prolongar(self):
        with patch('core.seguridad.time.time',return_value=1000):
            for _ in range(3):self.assertEqual(reservar_intento('127.0.0.1','usuario'),0)
            self.assertEqual(reservar_intento('otro','USUARIO'),301)
        with patch('core.seguridad.time.time',return_value=1301):
            self.assertEqual(reservar_intento('otro','usuario'),0)
        contenido=(Path(self.tmp.name)/'contador.json').read_text()
        self.assertNotIn('usuario',contenido);self.assertNotIn('127.0.0.1',contenido)

    def test_bloqueo_atomico_concurrente(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ejecutor:
            resultados=list(ejecutor.map(lambda n: reservar_intento('misma-ip',str(n)),range(20)))
        self.assertEqual(resultados.count(0),5)

    def test_http_csrf_antes_de_contar_y_limite_429(self):
        from django.conf import settings
        middleware=list(settings.MIDDLEWARE)
        middleware.insert(middleware.index('django.middleware.csrf.CsrfViewMiddleware')+1,'core.seguridad.LimiteLoginMiddleware')
        with override_settings(MIDDLEWARE=middleware):
            cliente=Client(enforce_csrf_checks=True)
            cliente.get('/login/')
            self.assertEqual(cliente.post('/login/',{'numero_usuario':'prueba'}).status_code,403)
            self.assertFalse((Path(self.tmp.name)/'contador.json').exists())
            datos={'numero_usuario':'prueba','csrfmiddlewaretoken':cliente.cookies['csrftoken'].value}
            for _ in range(3):self.assertEqual(cliente.post('/login/',datos).status_code,200)
            self.assertEqual(cliente.post('/login/',datos).status_code,429)

    def test_comparte_contador_con_otro_proceso(self):
        from django.conf import settings
        codigo="from django.conf import settings;import os;settings.configure(SECRET_KEY=os.environ['CLAVE'],LOGIN_RATE_DIRECTORY=os.environ['DIRECTORIO'],LOGIN_RATE_WINDOW=300,LOGIN_RATE_IP_LIMIT=5,LOGIN_RATE_ACCOUNT_LIMIT=3);from core.seguridad import reservar_intento;print(reservar_intento('misma-ip','misma-cuenta'))"
        for _ in range(3):self.assertEqual(reservar_intento('misma-ip','misma-cuenta'),0)
        env=dict(os.environ,CLAVE=settings.SECRET_KEY,DIRECTORIO=self.tmp.name)
        r=subprocess.run([sys.executable,'-B','-c',codigo],cwd=RAIZ,env=env,capture_output=True,text=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stderr);self.assertGreater(int(r.stdout),0)

    def test_middleware_incluye_admin_y_no_confia_en_forwarded_for(self):
        mw=LimiteLoginMiddleware(lambda r:HttpResponse())
        request=RequestFactory().post('/admin/login/',{'username':'cuenta'},REMOTE_ADDR='proxy',HTTP_X_FORWARDED_FOR='inventada')
        with patch('core.seguridad.reservar_intento',return_value=15) as limitar:
            respuesta=mw.process_view(request,None,(),{})
        limitar.assert_called_once_with('proxy','cuenta')
        self.assertEqual(respuesta.status_code,429);self.assertEqual(respuesta['Retry-After'],'15')
        self.assertIsNone(mw.process_view(RequestFactory().get('/login/'),None,(),{}))

    def test_fallo_almacenamiento_cierra_acceso(self):
        with patch('core.seguridad.reservar_intento',side_effect=OSError('secreto')):
            r=LimiteLoginMiddleware(lambda r:None).process_view(RequestFactory().post('/login/'),None,(),{})
        self.assertEqual(r.status_code,503);self.assertNotIn(b'secreto',r.content)

    def test_logging_no_filtra_excepciones_o_datos(self):
        try:raise ValueError('contraseña y datos privados')
        except ValueError:exc=sys.exc_info()
        record=logging.LogRecord('django.request',logging.ERROR,'',1,'SQL %s',('secreto',),exc)
        RegistroSeguro().filter(record)
        self.assertNotIn('secreto',record.getMessage());self.assertNotIn('privados',record.getMessage())
        self.assertIsNone(record.exc_info);self.assertIn('ValueError',record.getMessage())

    def test_no_cachear_datos_privados(self):
        r=RespuestaPrivadaMiddleware(lambda r:HttpResponse())(RequestFactory().get('/portal/cuenta/'))
        self.assertIn('no-store',r['Cache-Control'])

    def test_health_no_filtra_fallos_ni_admite_post(self):
        with patch('core.health.connection') as conexion:
            conexion.cursor.side_effect=DatabaseError('clave privada')
            r=healthz(RequestFactory().get('/healthz/'))
        self.assertEqual(r.status_code,503);self.assertNotIn(b'clave',r.content)
        self.assertEqual(healthz(RequestFactory().post('/healthz/')).status_code,405)


class AutenticacionSeguraTests(TestCase):
    def setUp(self):
        self.usuario=Usuario.objects.create_user('usuario-seguro','seguro@example.test',None,rol='ADMINISTRADOR')
        self.client=Client(enforce_csrf_checks=True)
        self.client.force_login(self.usuario)

    def test_logout_get_no_cambia_sesion_y_post_requiere_csrf(self):
        self.assertEqual(self.client.get('/logout/').status_code,405)
        self.assertIn('_auth_user_id',self.client.session)
        self.assertEqual(self.client.post('/logout/').status_code,403)
        self.client.get('/')
        token=self.client.cookies['csrftoken'].value
        self.assertEqual(self.client.post('/logout/',{'csrfmiddlewaretoken':token}).status_code,302)
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_login_csrf_y_metodos(self):
        self.client.logout()
        self.assertEqual(self.client.post('/login/',{'numero_usuario':'x','password':'x'}).status_code,403)
        self.assertEqual(self.client.put('/login/').status_code,403)  # CSRF antes de la vista.
        self.assertEqual(Client().put('/login/').status_code,405)

    def test_alta_inicial_interactiva_privada_y_no_superusuario(self):
        self.usuario.delete()
        with patch('sys.stdin.isatty',return_value=True),patch('getpass.getpass',return_value=secrets.token_urlsafe(30)):
            call_command('crear_administrador_inicial',numero='inicial',correo='inicial@example.test',verbosity=0)
        u=Usuario.objects.get();self.assertEqual(u.rol,'ADMINISTRADOR')
        self.assertFalse(u.is_superuser);self.assertFalse(u.is_staff);self.assertTrue(u.debe_cambiar_password)
        from django.contrib.admin.models import LogEntry
        self.assertEqual(LogEntry.objects.count(),1)
        with patch('sys.stdin.isatty',return_value=True),patch('getpass.getpass',return_value=secrets.token_urlsafe(30)):
            with self.assertRaises(CommandError):call_command('crear_administrador_inicial',numero='otro',correo='otro@example.test')

    def test_sin_terminal_no_crea_acceso(self):
        with patch('sys.stdin.isatty',return_value=False):
            with self.assertRaises(CommandError):call_command('crear_administrador_inicial',numero='otro',correo='otro@example.test')

    def test_alta_rechaza_clave_debil_y_revierte_si_falla_auditoria(self):
        self.usuario.delete()
        with patch('sys.stdin.isatty',return_value=True),patch('getpass.getpass',return_value='12345678'):
            with self.assertRaises(CommandError):call_command('crear_administrador_inicial',numero='inicial',correo='inicial@example.test')
        self.assertFalse(Usuario.objects.exists())
        with patch('sys.stdin.isatty',return_value=True),patch('getpass.getpass',return_value=secrets.token_urlsafe(30)),patch('core.management.commands.crear_administrador_inicial.LogEntry.objects.create',side_effect=DatabaseError('fallo sintético')):
            with self.assertRaises(DatabaseError):call_command('crear_administrador_inicial',numero='inicial',correo='inicial@example.test')
        self.assertFalse(Usuario.objects.exists())
