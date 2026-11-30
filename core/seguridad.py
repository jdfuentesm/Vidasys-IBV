"""Protecciones web productivas sin almacenar identificadores o contraseñas."""
import hashlib
import hmac
import json
import logging
import os
import time
from pathlib import Path
from django.conf import settings
from django.http import HttpResponse


class RegistroSeguro(logging.Filter):
    """Conserva nivel, estado y clase de error; descarta payload, URL y traceback."""
    def filter(self, record):
        if record.name == 'gunicorn.access':
            # El formato de Gunicorn solo incluye método, código y duración.
            return True
        estado = getattr(record, 'status_code', 0)
        error = type(record.exc_info[1]).__name__ if record.exc_info else 'ninguno'
        record.msg = 'evento=aplicacion nivel=%s estado=%s error=%s'
        record.args = (record.levelname, estado if isinstance(estado, int) else 0, error)
        record.exc_info = None
        record.exc_text = None
        record.stack_info = None
        return True


def reservar_intento(ip, identificador):
    """Ventana fija, límites por IP y por identificador entre workers Linux.

    Solo un servidor; no es un limitador distribuido. No confía en X-Forwarded-For.
    El contador no se reinicia con éxitos ni prolonga un bloqueo al ser rechazado.
    """
    import fcntl
    raiz = Path(settings.LOGIN_RATE_DIRECTORY)
    raiz.mkdir(mode=0o700, parents=True, exist_ok=True)
    if raiz.is_symlink() or raiz.stat().st_uid != os.getuid() or raiz.stat().st_mode & 0o077:
        raise OSError('Directorio de seguridad no privado.')
    claves = [hmac.new(settings.SECRET_KEY.encode(), valor.encode(), hashlib.sha256).hexdigest()
              for valor in ('ip:' + ip, 'cuenta:' + identificador.casefold()[:150])]
    limite = (settings.LOGIN_RATE_IP_LIMIT, settings.LOGIN_RATE_ACCOUNT_LIMIT)
    ahora = time.time()
    # Un solo inode estable para bloqueo entre procesos; nunca se reemplaza ni elimina.
    with open(raiz / 'contador.json', 'a+', encoding='utf-8', opener=lambda path, flags: os.open(
            path, flags | os.O_NOFOLLOW, 0o600)) as archivo:
        fcntl.flock(archivo, fcntl.LOCK_EX)
        archivo.seek(0)
        contenido = archivo.read()
        datos = json.loads(contenido) if contenido else {}
        datos = {k: v for k, v in datos.items() if v[0] > ahora}
        for clave, maximo in zip(claves, limite):
            if clave in datos and datos[clave][1] >= maximo:
                return max(1, int(datos[clave][0] - ahora) + 1)
        if len(datos) > 10000:
            return settings.LOGIN_RATE_WINDOW  # Sin crecimiento ilimitado ante abuso.
        for clave in claves:
            fin, cuenta = datos.get(clave, [ahora + settings.LOGIN_RATE_WINDOW, 0])
            datos[clave] = [fin, cuenta + 1]
        archivo.seek(0); archivo.truncate()
        json.dump(datos, archivo)
        archivo.flush()
    return 0


class LimiteLoginMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def process_view(self, request, view_func, view_args, view_kwargs):
        # Incluye el login alternativo de Django Admin; CSRF ya se verificó.
        if request.method != 'POST' or request.path_info not in ('/login/', '/admin/login/'):
            return None
        identificador = request.POST.get('numero_usuario', request.POST.get('username', ''))
        try:
            espera = reservar_intento(request.META.get('REMOTE_ADDR', ''), identificador.strip())
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            return HttpResponse('No se puede validar el acceso. Intente más tarde.', status=503)
        if espera:
            respuesta = HttpResponse('Demasiados intentos de acceso. Espere unos minutos e intente nuevamente.', status=429)
            respuesta['Retry-After'] = str(espera)
            respuesta['Cache-Control'] = 'no-store'
            return respuesta
        return None

    def __call__(self, request):
        return self.get_response(request)


class RespuestaPrivadaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        if not request.path.startswith('/static/'):
            respuesta['Cache-Control'] = 'no-store, private'
        return respuesta
