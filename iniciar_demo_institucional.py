"""Inicia F10.1 en loopback con SQLite en memoria y credenciales privadas."""

import argparse
import json
import os
from pathlib import Path
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comprobar', action='store_true', help='Genera y valida sin iniciar el servidor.')
    args = parser.parse_args()
    os.environ['DJANGO_SETTINGS_MODULE'] = 'demo_institucional.settings_local'

    import django

    django.setup()
    from django.core.management import call_command
    from django.db import connection

    from demo_institucional.antecedentes import completar_escenarios_locales
    from demo_institucional.escenario import generar_demo_local
    from simulacion.entorno import preparar_tablas
    from simulacion.validacion import validar

    try:
        preparar_tablas()
        escenario = generar_demo_local()
        resultado = validar(escenario)
        adicionales = completar_escenarios_locales(escenario)
        print(json.dumps({'escenario_2027': escenario.resumen, 'casos_adicionales': adicionales,
                          'comprobaciones_2027': resultado['comprobaciones']},
                         ensure_ascii=False), flush=True)
        if not args.comprobar:
            fd, ruta = tempfile.mkstemp(prefix='vidasys-demo-2027-', suffix='.json')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as archivo:
                    json.dump(escenario.claves, archivo, indent=2)
                print(f'Credenciales en archivo privado temporal {ruta}', flush=True)
                with escenario.reloj_acotado():
                    call_command('runserver', '127.0.0.1:8000',
                                 use_reloader=False, use_threading=False, insecure=True)
            finally:
                Path(ruta).unlink(missing_ok=True)
    finally:
        connection.close()


if __name__ == '__main__':
    main()
