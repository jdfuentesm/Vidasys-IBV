"""F9.1: contrato nativo en un clúster NUEVO y temporal, nunca en una BD existente.

python herramientas/probar_solvencia_pg.py [--postgres-bin /ruta/bin]
Requiere binarios PostgreSQL ya instalados. No instala ni usa Neon ni variables DB_*.
"""
import argparse
import getpass
import os
from pathlib import Path
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile

RAIZ=Path(__file__).resolve().parents[1]


def validar_cluster():
    raiz=Path(os.environ.get('VIDASYS_F91_CLUSTER','/no-autorizado')).resolve()
    token=os.environ.get('VIDASYS_F91_TOKEN','')
    if (raiz.parent!=Path(tempfile.gettempdir()).resolve() or not raiz.name.startswith('vidasys-f91-pg-')
        or not token or not (raiz/'autorizacion').is_file() or (raiz/'autorizacion').read_text()!=token):
        raise RuntimeError('Solo se admite el clúster efímero creado por este lanzador.')
    return raiz


def worker(integracion=False, recuperacion=False):
    raiz=validar_cluster()
    sys.path.insert(0,str(RAIZ))
    os.environ['DJANGO_SETTINGS_MODULE']='simulacion.settings'
    from django.conf import settings
    settings.DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','NAME':'vidasys_f91_test',
        'HOST':str(raiz/'socket'),'PORT':'55493','USER':getpass.getuser(),'PASSWORD':'',
        'TIME_ZONE':'America/El_Salvador'}}
    settings.PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher']
    import django
    django.setup()
    from django.apps import apps
    from django.db import connection
    from django.test.runner import DiscoverRunner

    if recuperacion:
        from herramientas.recuperacion_pg import ejecutar
        return ejecutar()

    if integracion:
        from herramientas.integracion_pg import ejecutar
        return ejecutar()

    class Runner(DiscoverRunner):
        def setup_databases(self,**kwargs):
            if connection.vendor!='postgresql' or connection.settings_dict['HOST']!=str(raiz/'socket'):
                raise RuntimeError('Destino distinto al clúster temporal.')
            with connection.cursor() as c:
                c.execute('SELECT current_database()');assert c.fetchone()[0]=='vidasys_f91_test'
            if connection.introspection.table_names():raise RuntimeError('La base debe estar vacía.')
            with connection.schema_editor() as editor:
                for model in apps.get_models():
                    if not model._meta.proxy:editor.create_model(model)
            with connection.cursor() as c:
                c.execute('ALTER TABLE obligacion ADD COLUMN monto_final NUMERIC(10,2) GENERATED ALWAYS AS (monto_original-monto_descuento) STORED')
                for nombre in ('27_solvencia_saldos_iniciales.sql','16_vw_acceso_portal_estudiante.sql',
                    '28_estado_cuenta_saldos_iniciales.sql','14_vw_resumen_cuenta_estudiante.sql','26_resumen_saldo_anuladas_f93.sql','demo_recalcular_estado.sql'):
                    c.execute((RAIZ/'database/scripts'/nombre).read_text())
                # Reaplicar la función no elimina vistas ni datos: migración idempotente.
                c.execute((RAIZ/'database/scripts/27_solvencia_saldos_iniciales.sql').read_text())
            return {}
        def teardown_databases(self,*args,**kwargs):connection.close()
    return Runner(verbosity=2,interactive=False).run_tests(['financiero.test_solvencia_f91'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--postgres-bin',type=Path)
    p.add_argument('--integracion',action='store_true',help='F9.3/F9.4: migraciones, integración y concurrencia nativas.')
    p.add_argument('--recuperacion',action='store_true',help='F9.5: respaldo y restauración en bases nuevas sintéticas.')
    p.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    args=p.parse_args()
    if args.integracion and args.recuperacion:p.error('Seleccione integración o recuperación, no ambas.')
    if args.worker:return worker(args.integracion,args.recuperacion)
    if os.name!='posix':
        print('PENDIENTE: ejecutar el ensayo nativo en Linux/WSL con sockets privados.');return 2
    nombres=('initdb','pg_ctl','createdb')
    binarios={n:str(args.postgres_bin/n) if args.postgres_bin else shutil.which(n) for n in nombres}
    if not all(v and Path(v).is_file() for v in binarios.values()):
        print('PENDIENTE: faltan binarios PostgreSQL; no se inició ningún clúster.');return 2
    if hasattr(os,'geteuid') and os.geteuid()==0:
        print('Ejecutar con usuario sin privilegios root; no se inició ningún clúster.');return 2
    with tempfile.TemporaryDirectory(prefix='vidasys-f91-pg-') as carpeta:
        raiz=Path(carpeta);(raiz/'socket').mkdir(mode=0o700)
        token=secrets.token_hex(32);(raiz/'autorizacion').write_text(token)
        env={k:v for k,v in os.environ.items() if not k.startswith(('PG','DB_')) and k!='DJANGO_SETTINGS_MODULE'};env.update(VIDASYS_F91_CLUSTER=str(raiz),VIDASYS_F91_TOKEN=token,PYTHONDONTWRITEBYTECODE='1')
        env['VIDASYS_PG_BIN']=str(Path(binarios['initdb']).resolve().parent)
        def ejecutar(nombre,*args):subprocess.run([binarios[nombre],*map(str,args)],env=env,check=True)
        ejecutar('initdb','-D',raiz/'data','-A','trust','--no-locale','-E','UTF8')
        iniciado=False
        try:
            ejecutar('pg_ctl','-D',raiz/'data','-l',raiz/'servidor.log','-w','start','-o',shlex.join(['-F','-k',str(raiz/'socket'),'-h','','-p','55493']))
            iniciado=True
            ejecutar('createdb','-h',raiz/'socket','-p','55493','-U',getpass.getuser(),'vidasys_f91_test')
            return subprocess.run([sys.executable,'-B',__file__,'--worker']+(['--integracion'] if args.integracion else [])+(['--recuperacion'] if args.recuperacion else []),env=env,cwd=RAIZ).returncode
        finally:
            if iniciado:ejecutar('pg_ctl','-D',raiz/'data','-m','immediate','-w','stop')


if __name__=='__main__':sys.exit(main())
