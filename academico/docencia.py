"""Acceso docente por expediente activo, sin cambiar el rol principal."""
from .models import Maestro

ROLES_DOCENTES = ('MAESTRO', 'DIRECTORA', 'PASTOR_PRINCIPAL')


def puede_ejercer(usuario):
    if not usuario.is_active or usuario.rol not in ROLES_DOCENTES:
        return False
    # La cuenta Maestro conserva su página vacía mientras se prepara su vínculo.
    return usuario.rol == 'MAESTRO' or Maestro.objects.filter(usuario=usuario, estado='ACTIVO').exists()


def tiene_cuenta_docente(maestro):
    cuenta = maestro.usuario
    return bool(cuenta and cuenta.is_active and cuenta.rol in ROLES_DOCENTES)
