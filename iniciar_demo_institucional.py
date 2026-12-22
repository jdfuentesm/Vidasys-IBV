"""Inicia F10.1 en loopback con SQLite en memoria y credenciales privadas."""

import argparse
from datetime import date
import json
from ipaddress import IPv4Address, IPv4Network
import os
from pathlib import Path
import tempfile


def ip_lan(valor):
    redes = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')
    try:
        ip = IPv4Address(valor)
    except ValueError:
        raise argparse.ArgumentTypeError('Indique una dirección IPv4 privada de este equipo.') from None
    if not any(ip in IPv4Network(red) for red in redes):
        raise argparse.ArgumentTypeError('Indique una dirección IPv4 privada de este equipo.')
    return str(ip)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modos = parser.add_mutually_exclusive_group()
    modos.add_argument('--limpia', action='store_true', help='Inicia solo con personal y catálogos.')
    modos.add_argument('--continuidad', action='store_true', help='Prepara la aceptación integral con diez expedientes.')
    parser.add_argument('--antecedentes-excel', type=Path, metavar='ARCHIVO',
                        help='Con continuidad, guarda el Excel ficticio en un archivo nuevo.')
    parser.add_argument('--fin-academico', type=date.fromisoformat, metavar='AAAA-MM-DD',
                        help='Con continuidad, selecciona el cierre académico del primer semestre.')
    parser.add_argument('--comprobar', action='store_true', help='Genera y valida sin iniciar el servidor.')
    parser.add_argument('--lan', type=ip_lan, metavar='IP', help='Escuchar solo en esta IPv4 privada del equipo.')
    args = parser.parse_args()
    if (args.antecedentes_excel or args.fin_academico) and not args.continuidad:
        parser.error('Las opciones de datos de prueba y cierre requieren --continuidad.')
    os.environ['DJANGO_SETTINGS_MODULE'] = 'demo_institucional.settings_local'

    import django

    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.db import connection

    from demo_institucional.antecedentes import completar_escenarios_locales
    from demo_institucional.escenario import generar_demo_limpia, generar_demo_local
    from demo_institucional.paridad import resumen_paridad
    from simulacion.entorno import preparar_tablas
    from simulacion.validacion import validar

    direccion = args.lan or '127.0.0.1'
    if args.lan:
        settings.ALLOWED_HOSTS = [*settings.ALLOWED_HOSTS, args.lan]
    try:
        preparar_tablas()
        if args.continuidad:
            from demo_institucional.continuidad import FIN_PROPUESTO, libro_historico, preparar

            escenario = preparar(args.fin_academico or FIN_PROPUESTO)
            libro, filas = libro_historico(escenario.estudiantes)
            if args.antecedentes_excel:
                with args.antecedentes_excel.open('xb') as archivo:
                    archivo.write(libro)
            informe = {
                'modalidad': 'continuidad', 'expedientes_demo': [str(e) for e in escenario.estudiantes],
                'ciclos_programados': [2, 4], 'materias_por_ciclo': 6, 'antecedentes_disponibles': filas,
                'matriculas': 0, 'cobros': 0,
            }
        elif args.limpia:
            escenario = generar_demo_limpia()
            informe = {'modalidad': 'limpia', 'catalogos': escenario.resumen}
        else:
            escenario = generar_demo_local()
            resultado = validar(escenario)
            adicionales = completar_escenarios_locales(escenario)
            from core.models import RelojDemo
            RelojDemo.objects.update_or_create(pk=1, defaults={'instante': escenario.reloj})
            informe = {'escenario_2027': escenario.resumen, 'casos_adicionales': adicionales,
                       'comprobaciones_2027': resultado['comprobaciones'],
                       'paridad': resumen_paridad(escenario)}
        print(json.dumps(informe, ensure_ascii=False), flush=True)
        if not args.comprobar:
            fd, ruta = tempfile.mkstemp(prefix='vidasys-demo-2027-', suffix='.json')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as archivo:
                    json.dump(escenario.claves, archivo, indent=2)
                print(f'Credenciales en archivo privado temporal {ruta}', flush=True)
                call_command('runserver', f'{direccion}:8000',
                             use_reloader=False, use_threading=False, insecure=True)
            finally:
                Path(ruta).unlink(missing_ok=True)
    finally:
        connection.close()


if __name__ == '__main__':
    main()
