"""Tiempo institucional. Los controles técnicos siguen usando su reloj real."""
from contextlib import contextmanager
from contextvars import ContextVar

from django.utils import timezone

_instante = ContextVar('instante_institucional', default=None)


def ahora():
    return _instante.get() or timezone.now()


def fecha_local(valor=None):
    if valor is None:
        valor = _instante.get()
    return timezone.localdate(valor) if valor is not None else timezone.localdate()


def simulado():
    return _instante.get()


@contextmanager
def usar_instante(instante):
    token = _instante.set(instante)
    try:
        yield
    finally:
        _instante.reset(token)
