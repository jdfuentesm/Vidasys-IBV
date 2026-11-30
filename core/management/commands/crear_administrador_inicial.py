"""Alta inicial interactiva: no acepta claves en argumentos ni en variables."""
import getpass
from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from core.models import Usuario


class Command(BaseCommand):
    help = 'Crear la primera cuenta institucional, sin superusuario y con cambio obligatorio de clave.'

    def add_arguments(self, parser):
        parser.add_argument('--numero', required=True)
        parser.add_argument('--correo', required=True)

    def handle(self, *args, **options):
        if not __import__('sys').stdin.isatty():
            raise CommandError('Requiere una terminal interactiva privada.')
        clave = getpass.getpass('Contraseña temporal (no se mostrará): ')
        if clave != getpass.getpass('Confirme la contraseña: '):
            raise CommandError('Las contraseñas no coinciden.')
        with transaction.atomic():
            if connection.vendor == 'postgresql':
                with connection.cursor() as cursor:
                    cursor.execute('SELECT pg_advisory_xact_lock(824617204)')
            if Usuario.objects.exists():
                raise CommandError('Ya existen usuarios. Utilice la gestión institucional, sin crear otro acceso inicial.')
            usuario = Usuario(numero_usuario=options['numero'], correo_acceso=options['correo'],
                rol='ADMINISTRADOR', estado_cuenta='ACTIVA', debe_cambiar_password=True,
                is_staff=False, is_superuser=False)
            try:
                validate_password(clave, usuario)
                usuario.set_password(clave)
                usuario.full_clean()
            except ValidationError as error:
                raise CommandError('No cumple las validaciones de cuenta o contraseña.') from error
            usuario.save(force_insert=True)
            LogEntry.objects.create(user_id=usuario.pk, content_type_id=ContentType.objects.get_for_model(Usuario).pk,
                object_id=str(usuario.pk), object_repr=str(usuario), action_flag=ADDITION,
                change_message='Alta institucional inicial; requiere cambio de contraseña.')
        self.stdout.write('Cuenta inicial creada. Cambie la contraseña al ingresar y cree los demás roles desde /usuarios/.')
