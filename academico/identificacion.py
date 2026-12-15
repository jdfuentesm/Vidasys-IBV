"""Asignación de códigos de estudiante en la transacción de alta."""

from django.db import connection
from django.utils import timezone

from .models import CorrelativoEstudiante, Estudiante, SolicitudAltaEstudiante


def asignar_codigo(estudiante):
    anio = timezone.localdate().year
    prefijo = f'IBV-{anio:04}-'
    tabla = connection.ops.quote_name(CorrelativoEstudiante._meta.db_table)
    # La primera sentencia escribe: en SQLite evita escalar un bloqueo de lectura.
    with connection.cursor() as cursor:
        cursor.execute(
            f'INSERT INTO {tabla} (anio, ultimo) VALUES (%s, 0) ON CONFLICT (anio) DO NOTHING',
            [anio],
        )
    correlativo = CorrelativoEstudiante.objects.select_for_update().get(pk=anio)
    ultimo = correlativo.ultimo
    if ultimo == 0:
        for codigo in Estudiante.objects.filter(codigo_estudiante__istartswith=prefijo).values_list(
                'codigo_estudiante', flat=True).iterator():
            sufijo = codigo[len(prefijo):]
            if sufijo.isascii() and sufijo.isdecimal() and len(sufijo) <= 18:
                ultimo = max(ultimo, int(sufijo))
    while True:
        ultimo += 1
        codigo = f'{prefijo}{ultimo:04}'
        if not Estudiante.objects.filter(codigo_estudiante__iexact=codigo).exists():
            break
    correlativo.ultimo = ultimo
    correlativo.save(update_fields=['ultimo'])
    estudiante.codigo_estudiante = codigo


def reservar_alta(clave, actor):
    tabla = connection.ops.quote_name(SolicitudAltaEstudiante._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(
            f'INSERT INTO {tabla} (clave, actor_id) VALUES (%s, %s) ON CONFLICT (clave) DO NOTHING',
            [clave if connection.vendor == 'postgresql' else clave.hex, actor],
        )
        nueva = cursor.rowcount == 1
    return SolicitudAltaEstudiante.objects.select_for_update().get(pk=clave), nueva
