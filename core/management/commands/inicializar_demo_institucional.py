"""Carga privada en una base de capacitación previamente aprovisionada."""

import json
import os
from contextlib import suppress
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from demo_institucional.carga_pg import PERFIL, cargar_escenario_pg
from demo_institucional.paridad import resumen_paridad


class Command(BaseCommand):
    help = 'Inicializar el escenario completo en una base exclusiva de capacitación vacía.'

    def add_arguments(self, parser):
        parser.add_argument('--confirmar-destino-demo', action='store_true')
        parser.add_argument('--credenciales', required=True)

    def handle(self, *args, **opciones):
        if (settings.SETTINGS_MODULE != PERFIL or not opciones['confirmar_destino_demo']
                or connection.vendor != 'postgresql'):
            raise CommandError('La carga requiere el perfil PostgreSQL de capacitación y confirmación explícita.')
        destino = Path(opciones['credenciales']).expanduser().resolve()
        publicas = [Path(settings.BASE_DIR), *(Path(carpeta) for carpeta in
                    (settings.STATIC_ROOT, settings.MEDIA_ROOT) if carpeta)]
        if any(destino.is_relative_to(carpeta.resolve()) for carpeta in publicas):
            raise CommandError('Las credenciales deben guardarse fuera del repositorio y de carpetas públicas.')
        creado = False
        try:
            with transaction.atomic():
                # connection_created verifica TLS, identidades y privilegios antes de cada sesión nueva.
                with connection.cursor() as cursor:
                    cursor.execute('SELECT pg_advisory_xact_lock(824617210)')
                modelos = (modelo for app in ('core', 'academico', 'financiero')
                           for modelo in apps.get_app_config(app).get_models()
                           if not modelo._meta.proxy)
                if any(modelo.objects.exists() for modelo in modelos):
                    raise CommandError('La base de capacitación contiene datos de aplicación. Carga rechazada.')
                descriptor = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                creado = True
                with os.fdopen(descriptor, 'w', encoding='utf-8') as archivo:
                    carga = cargar_escenario_pg()
                    informe = resumen_paridad(carga)
                    json.dump(carga.claves, archivo, indent=2)
                    archivo.flush()
                    os.fsync(archivo.fileno())
        except Exception as error:
            if creado:
                with suppress(OSError):
                    destino.unlink(missing_ok=True)
            if isinstance(error, CommandError):
                raise
            raise CommandError(
                'La carga fue rechazada. Revise la identidad DEMO, el esquema, los permisos y el archivo privado.'
            ) from None
        self.stdout.write(json.dumps({'paridad': informe}, ensure_ascii=False))
        self.stdout.write('Carga de capacitación completada. Entregue las claves por un canal privado.')
