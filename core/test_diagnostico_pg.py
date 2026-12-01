import os
import subprocess
from contextlib import nullcontext
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import skipUnless
from unittest.mock import MagicMock, patch

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError
from django.test import SimpleTestCase, override_settings
from psycopg2 import OperationalError as ErrorLibpq

from core.diagnostico_pg import ErrorDiagnosticoPG, revisar_ca_postgresql, verificar_rol_web
from core.management.commands import auditar_destino_pg


def error_pg(codigo, mensaje):
    # Django encadena la excepción original del driver.
    original = ErrorLibpq(mensaje)
    error = OperationalError(mensaje)
    error.__cause__ = original if codigo is None else ErrorConSQLSTATE(codigo, mensaje)
    return error


class ErrorConSQLSTATE(Exception):
    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.pgcode = codigo


@override_settings(SETTINGS_MODULE='config.settings_production')
class DiagnosticoArranqueTests(SimpleTestCase):
    def setUp(self):
        self.conexion = self.enterContext(patch.object(auditar_destino_pg, 'connection'))
        self.inspeccionar = self.enterContext(patch.object(auditar_destino_pg, 'inspeccionar'))
        self.conexion.vendor = 'postgresql'
        self.conexion.connection = None
        self.conexion.settings_dict = {'OPTIONS': {}}
        self.inspeccionar.return_value = {'bloqueantes': []}

    def auditar(self):
        self.stdout, self.stderr = StringIO(), StringIO()
        call_command('auditar_destino_pg', exigir_listo=True, stdout=self.stdout, stderr=self.stderr)

    def comprobar_fallo(self, diagnostico):
        with self.assertRaisesMessage(CommandError, diagnostico) as fallo:
            self.auditar()
        self.assertTrue(fallo.exception.__suppress_context__)
        for texto in (str(fallo.exception), self.stdout.getvalue(), self.stderr.getvalue()):
            self.assertNotIn('dato-privado', texto)

    def test_fallos_antes_de_obtener_sesion(self):
        casos = (
            ('could not translate host name', 'etapa=dns categoria=resolucion_fallida'),
            ('Connection refused', 'etapa=tcp categoria=conexion_rechazada'),
            ('Network is unreachable', 'etapa=tcp categoria=red_no_disponible'),
            ('root certificate file', 'etapa=certificado_ca categoria=ca_invalida'),
            ('SSL error: certificate verify failed', 'etapa=tls categoria=negociacion_o_verificacion_fallida'),
            ('password authentication failed', 'etapa=autenticacion categoria=credenciales_o_acceso_rechazados'),
            ('timeout expired', 'etapa=conexion categoria=tiempo_espera_conexion'),
            ('error desconocido', 'etapa=conexion categoria=fallo_conexion_sin_detalle'),
        )
        for mensaje, esperado in casos:
            with self.subTest(esperado=esperado):
                self.conexion.ensure_connection.side_effect = error_pg(None, mensaje + ' dato-privado')
                self.comprobar_fallo(esperado)
        self.inspeccionar.assert_not_called()

    def test_sqlstate_tiene_prioridad_y_no_expone_detalles(self):
        self.conexion.ensure_connection.side_effect = error_pg('28P01', 'SSL error: dato-privado')
        self.comprobar_fallo('etapa=autenticacion categoria=credenciales_o_acceso_rechazados sqlstate=28P01')
        self.inspeccionar.assert_not_called()

    def test_inicializacion_de_sesion_se_distingue_de_conexion(self):
        self.conexion.connection = object()
        self.conexion.ensure_connection.side_effect = error_pg('42501', 'dato-privado')
        self.comprobar_fallo('etapa=inicio_sesion categoria=permiso_insuficiente sqlstate=42501')
        self.inspeccionar.assert_not_called()

    def test_ca_ilegible_impide_conectar(self):
        with TemporaryDirectory() as directorio:
            self.conexion.settings_dict['OPTIONS']['sslrootcert'] = str(Path(directorio) / 'dato-privado')
            self.comprobar_fallo('etapa=certificado_ca categoria=ca_no_disponible_o_ilegible')
        self.conexion.ensure_connection.assert_not_called()
        self.inspeccionar.assert_not_called()

    def test_ca_legible_y_ca_del_sistema(self):
        with TemporaryDirectory() as directorio:
            ca = Path(directorio) / 'ca.pem'
            ca.write_bytes(b'')
            with self.assertRaises(ErrorDiagnosticoPG):
                revisar_ca_postgresql({'sslrootcert': str(ca)})
            ca.write_bytes(b'contenido de prueba')
            revisar_ca_postgresql({'sslrootcert': str(ca)})
        revisar_ca_postgresql({'sslrootcert': 'system'})

    def test_sqlstate_y_tiempo_de_espera_en_consultas(self):
        casos = (
            ('57014', 'canceling statement due to statement timeout', 'tiempo_espera_consulta'),
            ('57014', 'canceling statement due to user request', 'consulta_cancelada'),
            ('55P03', 'canceling statement due to lock timeout', 'tiempo_espera_bloqueo'),
            ('42501', 'permission denied', 'permiso_insuficiente'),
            ('42P01', 'relation does not exist', 'error_postgresql'),
        )
        for codigo, mensaje, categoria in casos:
            with self.subTest(categoria=categoria):
                self.inspeccionar.side_effect = error_pg(codigo, mensaje + ' dato-privado')
                self.comprobar_fallo(f'etapa=consultas_auditoria categoria={categoria} sqlstate={codigo}')

    def test_rol_invalido_o_fallo_de_consulta_cierran_la_conexion(self):
        conexion = SimpleNamespace(
            wrap_database_errors=nullcontext(), connection=MagicMock(), close=MagicMock()
        )
        self.conexion.ensure_connection.side_effect = lambda: verificar_rol_web(None, conexion)
        cursor = conexion.connection.cursor.return_value.__enter__.return_value
        for fila in ((False, False, True), None):
            with self.subTest(fila=fila):
                cursor.fetchone.return_value = fila
                self.comprobar_fallo('etapa=rol_web categoria=rol_no_autorizado')
        cursor.execute.side_effect = error_pg('42501', 'dato-privado')
        self.comprobar_fallo('etapa=rol_web categoria=permiso_insuficiente sqlstate=42501')
        self.assertEqual(conexion.close.call_count, 3)
        self.inspeccionar.assert_not_called()

    def test_excepcion_imprevista_se_sanitiza(self):
        self.inspeccionar.side_effect = OSError('dato-privado')
        self.comprobar_fallo('etapa=consultas_auditoria categoria=error_interno')

    def test_exito_y_bloqueantes_mantienen_contrato(self):
        self.auditar()
        self.assertIn('etapa=conexion estado=ok', self.stderr.getvalue())
        self.assertIn('etapa=consultas_auditoria estado=ok', self.stderr.getvalue())
        self.inspeccionar.return_value = {'bloqueantes': ['Falta tabla: usuario']}
        with self.assertRaisesMessage(CommandError, 'categoria=bloqueantes_detectados'):
            self.auditar()
        self.assertNotIn('etapa=consultas_auditoria estado=ok', self.stderr.getvalue())


@skipUnless(os.name == 'posix', 'El script de Render requiere un entorno POSIX.')
class ArranqueProductivoTests(SimpleTestCase):
    def test_el_script_no_arranca_gunicorn_si_falla_el_diagnostico(self):
        with TemporaryDirectory() as directorio:
            ruta = Path(directorio)
            python = ruta / 'python'
            python.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$*"\n'
                '[ "$2" != auditar_destino_pg ] || exit 1\n'
            )
            gunicorn = ruta / 'gunicorn'
            gunicorn.write_text('#!/bin/sh\necho gunicorn ejecutado\n')
            python.chmod(0o700)
            gunicorn.chmod(0o700)
            resultado = subprocess.run(
                ['sh', 'deploy/start.sh'], cwd=settings.BASE_DIR, capture_output=True,
                env={**os.environ, 'PATH': f'{ruta}{os.pathsep}{os.defpath}',
                     'DJANGO_SETTINGS_MODULE': 'config.settings_production'},
                text=True, timeout=10,
            )
        self.assertEqual(resultado.returncode, 1)
        self.assertEqual(resultado.stdout.splitlines(), [
            'manage.py check --deploy --fail-level WARNING',
            'manage.py auditar_destino_pg --exigir-listo',
        ])
