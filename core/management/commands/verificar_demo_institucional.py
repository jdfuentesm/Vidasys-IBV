from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from academico.models import Estudiante, Materia
from core.models import Usuario
from demo_institucional.nomina import cargar_nomina


class Command(BaseCommand):
    help = 'Verificar el destino de capacitación y la presencia del catálogo y cuentas de práctica.'

    def handle(self, *args, **options):
        if settings.SETTINGS_MODULE != 'config.settings_demo_institucional_pg':
            raise CommandError('Se requiere el perfil PostgreSQL de capacitación.')
        try:
            cargar_nomina()
            connection.ensure_connection()
            listo = (
                Materia.objects.count() >= 24
                and Estudiante.objects.filter(codigo_estudiante__startswith='DEMO-2027-').count() >= 40
                and set(Usuario.objects.values_list('rol', flat=True)) == set(dict(Usuario.ROLES))
            )
        except Exception:
            raise CommandError('No se pudo comprobar la identidad y carga del entorno de capacitación.') from None
        if not listo:
            raise CommandError('Falta la carga base de capacitación.')
        self.stdout.write('Destino DEMO verificado.')
