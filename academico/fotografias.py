"""Normalización de retratos privados antes de persistirlos."""

from io import BytesIO

from django.core.exceptions import ValidationError
from PIL import Image, ImageOps

MAX_ENTRADA = 5 * 1024 * 1024
MAX_SALIDA = 256 * 1024
FORMATOS = ('JPEG', 'PNG', 'WEBP')


def optimizar(archivo):
    if archivo.size > MAX_ENTRADA:
        raise ValidationError('La fotografía debe ocupar como máximo 5 MB.')
    try:
        with Image.open(archivo, formats=FORMATOS) as imagen:
            ancho, alto = imagen.size
            if ancho > 4096 or alto > 4096 or ancho * alto > 12_000_000:
                raise ValidationError('Use una imagen de hasta 4096 píxeles por lado y 12 megapíxeles.')
            if getattr(imagen, 'is_animated', False):
                raise ValidationError('Seleccione una fotografía fija.')
            foto = ImageOps.exif_transpose(imagen).convert('RGB')
            foto.thumbnail((512, 512))
            salida = BytesIO()
            # Un lienzo nuevo evita copiar EXIF, ICC u otros metadatos.
            limpia = Image.new('RGB', foto.size)
            limpia.paste(foto)
            limpia.save(salida, 'JPEG', quality=82, optimize=True)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError('Seleccione una fotografía JPEG, PNG o WebP válida.') from None
    if salida.tell() > MAX_SALIDA:
        raise ValidationError('La fotografía optimizada supera el límite de almacenamiento.')
    return salida.getvalue()
