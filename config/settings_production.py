"""Perfil institucional HTTPS. Nunca lee credenciales implícitas de un .env."""
import os
import sys
from django.core.exceptions import ImproperlyConfigured

_required = ('SECRET_KEY', 'ALLOWED_HOSTS', 'CSRF_TRUSTED_ORIGINS',
             'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'DB_HOST', 'DB_PORT')
if any(not os.environ.get(key) for key in _required):
    raise ImproperlyConfigured('Producción requiere todas las variables explícitas de conexión, hosts y clave.')
if os.environ.get('VIDASYS_DEMO') or os.environ.get('ENSAYO_ACTIVO'):
    raise ImproperlyConfigured('Producción no admite los perfiles de demo o ensayo.')
if any(arg in ('flush', 'test', 'runserver', 'sembrar_demo_pg', 'preparar_demo_pg') for arg in sys.argv[1:]):
    raise ImproperlyConfigured('Operación no permitida en el perfil productivo.')
if 'migrate' in sys.argv[1:] and os.environ.get('DJANGO_SETTINGS_MODULE') != 'config.settings_migration':
    raise ImproperlyConfigured('Las migraciones requieren el perfil DDL separado y una ventana autorizada.')

from .settings_deploy import *  # noqa: E402,F403

if str(DATABASES['default']['HOST']).startswith('/'):
    raise ImproperlyConfigured('El perfil productivo remoto exige TLS verificado, no sockets locales.')
if FINANCIERO_CALENDARIO_BACKEND != 'postgresql':
    raise ImproperlyConfigured('El calendario productivo debe persistir en PostgreSQL.')
if any(host.startswith('.') or ':' in host for host in ALLOWED_HOSTS):
    raise ImproperlyConfigured('Use nombres de host explícitos sin puertos ni subdominios comodín.')
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
X_FRAME_OPTIONS = 'DENY'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
AUTH_PASSWORD_VALIDATORS[1] = {
    'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    'OPTIONS': {'min_length': 12},
}
LOGIN_RATE_DIRECTORY = os.environ.get('LOGIN_RATE_DIRECTORY', '/tmp/vidasys-login-rate')
LOGIN_RATE_WINDOW = 300
LOGIN_RATE_IP_LIMIT = 120
LOGIN_RATE_ACCOUNT_LIMIT = 10
MIDDLEWARE.insert(MIDDLEWARE.index('django.middleware.csrf.CsrfViewMiddleware') + 1,
                  'core.seguridad.LimiteLoginMiddleware')
MIDDLEWARE.append('core.seguridad.RespuestaPrivadaMiddleware')
LOGGING['handlers']['console']['filters'] = ['sin_datos']
LOGGING['filters'] = {'sin_datos': {'()': 'core.seguridad.RegistroSeguro'}}
# La excepción completa puede contener SQL, valores o secretos: nunca se envía a correo.
ADMINS = []
# Decisiones explícitas: no comprometer subdominios ajenos de Render con preload;
# no hay correo transaccional ni recuperación por email (restablecimiento institucional).
# Se conserva el backend dummy, sin fingir SMTP ni imprimir mensajes/contraseñas.
SILENCED_SYSTEM_CHECKS = ['security.W005', 'security.W021', 'mail.E001']

# El proceso web jamás acepta el propietario DDL o un administrador del clúster.
if os.environ.get('DJANGO_SETTINGS_MODULE') != 'config.settings_migration':
    from django.db.backends.signals import connection_created

    def verificar_rol_web(sender, connection, **kwargs):
        with connection.connection.cursor() as cursor:
            cursor.execute("""SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls,
                has_schema_privilege(current_user, 'public', 'CREATE'),
                EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='public' AND pg_has_role(current_user,c.relowner,'USAGE'))
                FROM pg_roles WHERE rolname=current_user""")
            if any(cursor.fetchone()):
                connection.close()
                raise ImproperlyConfigured('El rol web debe carecer de privilegios DDL y administrativos.')

    connection_created.connect(verificar_rol_web, weak=False, dispatch_uid='vidasys-rol-web')
