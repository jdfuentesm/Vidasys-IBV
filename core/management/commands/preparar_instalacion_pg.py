import os
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from core.instalacion_pg import instalar_vacio


class Command(BaseCommand):
    help = 'Instalar el esquema declarado SOLO en una base NUEVA vacía confirmada; nunca una actualización.'

    def add_arguments(self, parser):
        parser.add_argument('--base-esperada', required=True)
        parser.add_argument('--confirmar-base-nueva', action='store_true')

    def handle(self, *args, **options):
        if (settings.SETTINGS_MODULE != 'config.settings_migration' or not options['confirmar_base_nueva']
                or options['base_esperada'] != os.environ.get('DB_NAME')
                or options['base_esperada'] != connection.settings_dict['NAME']):
            raise CommandError('Exige settings_migration, identidad explícita y confirmación de base nueva.')
        with connection.cursor() as cursor:
            cursor.execute('SELECT current_database()')
            if cursor.fetchone()[0] != options['base_esperada']:
                raise CommandError('La conexión no corresponde a la base nueva confirmada.')
        instalar_vacio()
        self.stdout.write('Esquema declarado instalado sin cuentas ni datos de simulación. No reutilizar en una base existente.')
