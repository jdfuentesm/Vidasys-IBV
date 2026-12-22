import json
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.test import SimpleTestCase, override_settings

from core.management.commands import auditar_destino_pg


@override_settings(SETTINGS_MODULE='config.settings_production')
class AuditoriaTLSClienteTests(SimpleTestCase):
    def setUp(self):
        self.conexion = self.enterContext(patch.object(auditar_destino_pg, 'connection'))
        self.enterContext(patch.object(auditar_destino_pg, 'transaction'))
        modelos = self.enterContext(patch.object(auditar_destino_pg, 'apps'))
        modelos.get_models.return_value = []
        self.enterContext(patch.object(auditar_destino_pg, 'MigrationLoader'))

        self.cliente = self.conexion.connection
        self.cliente.info.ssl_in_use = True
        self.cliente.info.ssl_attribute.side_effect = {
            'protocol': 'TLSv1.3', 'cipher': 'TLS_AES_256_GCM_SHA384',
        }.__getitem__
        self.cliente.get_dsn_parameters.return_value = {'sslmode': 'verify-full'}

        self.conexion.vendor = 'postgresql'
        self.conexion.settings_dict = {'OPTIONS': {}}
        self.conexion.introspection.table_names.return_value = []
        self.cursor = self.conexion.cursor.return_value.__enter__.return_value
        sql = (Path(settings.BASE_DIR)
               / 'database/scripts/27_solvencia_saldos_iniciales.sql').read_text()
        self.filas = [
            (170012,), (False,) * 6, (False,),
            (sql.split('$$')[1],), ('función',),
            ('vista',), ("estado_obligacion <> 'ANULADA'",), ('vista',), ('s',),
        ]
        self.salida = StringIO()

    def auditar(self):
        self.cursor.fetchone.side_effect = self.filas
        call_command('auditar_destino_pg', exigir_listo=True, stdout=self.salida, stderr=StringIO())

    def test_acepta_tls_verificado_con_backend_sin_tls(self):
        self.auditar()
        informe = json.loads(self.salida.getvalue())
        self.assertEqual(informe['bloqueantes'], [])
        self.assertIs(informe['tls_backend'], False)
        self.assertEqual(informe['tls_cliente'], {
            'activo': True, 'sslmode': 'verify-full',
            'protocolo': 'TLSv1.3', 'cifrado': 'TLS_AES_256_GCM_SHA384',
        })

    def test_rechaza_cliente_sin_tls_aunque_backend_reporte_tls(self):
        self.filas[2] = (True,)
        self.cliente.info.ssl_in_use = False
        with self.assertRaises(CommandError):
            self.auditar()
        informe = json.loads(self.salida.getvalue())
        self.assertIs(informe['tls_backend'], True)
        self.assertIs(informe['tls_cliente']['activo'], False)
        self.assertEqual(informe['bloqueantes'], [
            'La conexión productiva del cliente no tiene TLS activo.',
        ])
        self.cliente.info.ssl_attribute.assert_not_called()

    def test_rechaza_tls_con_modo_de_verificacion_insuficiente(self):
        self.filas[2] = (True,)
        for modo in ('require', 'verify-ca', 'prefer', None):
            with self.subTest(sslmode=modo):
                self.salida = StringIO()
                self.cliente.get_dsn_parameters.return_value = (
                    {} if modo is None else {'sslmode': modo}
                )
                with self.assertRaises(CommandError):
                    self.auditar()
                informe = json.loads(self.salida.getvalue())
                self.assertEqual(informe['bloqueantes'], [
                    'La conexión productiva del cliente requiere sslmode=verify-full.',
                ])

    def test_rechaza_fallo_de_conexion_sin_exponer_detalles(self):
        self.conexion.cursor.side_effect = DatabaseError(
            'fallo de validación de certificado con detalles privados'
        )
        with self.assertRaisesMessage(CommandError, 'No se pudo comprobar el destino'):
            self.auditar()
        self.assertEqual(self.salida.getvalue(), '')
