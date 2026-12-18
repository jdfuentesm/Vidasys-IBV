"""Lectura local de la nómina nominal, suministrada fuera del código y de los estáticos."""

import json
import os
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .catalogo import DOCENTES, PERSONAL


@lru_cache(maxsize=1)
def cargar_nomina():
    try:
        ruta = Path(os.environ['F10_NOMINA_ARCHIVO']).resolve(strict=True)
        raices = (settings.BASE_DIR, settings.STATIC_ROOT, settings.MEDIA_ROOT)
        if any(ruta.is_relative_to(Path(raiz).resolve()) for raiz in raices if raiz):
            raise ValueError
        with ruta.open(encoding='utf-8-sig') as archivo:
            datos = json.load(archivo)
        personal, docentes = datos['personal'], datos['docentes']
        if not isinstance(personal, dict) or not isinstance(docentes, dict):
            raise ValueError
        if set(personal) != {cuenta for cuenta, _ in PERSONAL} or set(docentes) != set(DOCENTES):
            raise ValueError
        if any(not isinstance(partes, list) or len(partes) != 2 for partes in docentes.values()):
            raise ValueError
        vinculos = datos.get('vinculos_docentes', {})
        cuentas_duales = {cuenta for cuenta, rol in PERSONAL if rol in ('DIRECTORA', 'PASTOR_PRINCIPAL')}
        if (not isinstance(vinculos, dict) or not set(vinculos) <= cuentas_duales
                or any(not isinstance(codigo, str) or codigo not in DOCENTES for codigo in vinculos.values())
                or len(set(vinculos.values())) != len(vinculos)):
            raise ValueError
        nombres = [*personal.values(), *(nombre for partes in docentes.values() for nombre in partes)]
        if any(not isinstance(nombre, str) or not nombre.strip() or len(nombre) > 100 for nombre in nombres):
            raise ValueError
        return datos
    except (KeyError, OSError, TypeError, ValueError):
        raise ImproperlyConfigured(
            'Configure F10_NOMINA_ARCHIVO con la nómina de capacitación fuera del repositorio y de los estáticos.'
        ) from None
