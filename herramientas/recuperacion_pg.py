"""Ensayo pg_dump/pg_restore; solo clúster nuevo, privado y autorizado por nonce."""
import getpass
import hashlib
import json
import os
from pathlib import Path
import subprocess
from datetime import datetime, timezone
import psycopg2
from django.db import connection
from herramientas.probar_solvencia_pg import validar_cluster
from herramientas.integracion_pg import verificar, escenario, rol_aplicacion


def _firma(conn):
    """Huellas internas; no devuelve filas, hashes de contraseñas ni datos personales."""
    raiz = validar_cluster()
    if conn.info.host != str(raiz / 'socket') or conn.info.dbname not in ('vidasys_f91_test', 'vidasys_f95_restaurada'):
        raise RuntimeError('Las firmas solo se calculan en el ensayo privado.')
    with conn.cursor() as c:
        c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
        tablas = [r[0] for r in c.fetchall()]
        datos = {}
        for tabla in tablas:
            c.execute('SELECT * FROM ' + psycopg2.extensions.quote_ident(tabla, conn))
            def valor(obj):
                if isinstance(obj, datetime) and obj.tzinfo:
                    return obj.astimezone(timezone.utc).isoformat()
                return str(obj)
            filas = sorted(json.dumps(r, default=valor, sort_keys=True) for r in c.fetchall())
            datos[tabla] = hashlib.sha256('\n'.join(filas).encode()).hexdigest()
        catalogo = []
        for sql in (
            "SELECT conrelid::regclass::text,conname,pg_get_constraintdef(oid) FROM pg_constraint WHERE connamespace='public'::regnamespace ORDER BY 1,2",
            "SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY 1,2",
            "SELECT viewname,definition FROM pg_views WHERE schemaname='public' ORDER BY 1",
            "SELECT proname,pg_get_functiondef(oid) FROM pg_proc WHERE pronamespace='public'::regnamespace ORDER BY 1,2",
            "SELECT tgrelid::regclass::text,tgname,pg_get_triggerdef(oid) FROM pg_trigger WHERE NOT tgisinternal ORDER BY 1,2",
        ):
            c.execute(sql)
            filas = c.fetchall()
            if 'FROM pg_constraint' in sql:
                normalizadas = []
                for tabla, nombre, definicion in filas:
                    if definicion.startswith('CHECK '):
                        # pg_dump/restore vuelve a parsear casts de ARRAY/text.
                        # Comparar ambos mediante el MISMO parser, sin borrar casts
                        # por regex ni modificar la restricción de la tabla original.
                        c.execute('CREATE TEMP TABLE f95_comparar (LIKE ' + psycopg2.extensions.quote_ident(tabla, conn) + ')')
                        c.execute('ALTER TABLE f95_comparar ADD CONSTRAINT f95_check ' + definicion)
                        c.execute("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='pg_temp.f95_comparar'::regclass AND conname='f95_check'")
                        definicion = c.fetchone()[0]
                        c.execute('DROP TABLE pg_temp.f95_comparar')
                    normalizadas.append((tabla, nombre, definicion))
                filas = normalizadas
            catalogo.append(filas)
        c.execute("SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY 1")
        secuencias = {}
        for (nombre,) in c.fetchall():
            c.execute('SELECT last_value,is_called FROM ' + psycopg2.extensions.quote_ident(nombre, conn))
            secuencias[nombre] = c.fetchone()
    return {'datos': datos, 'catalogo': catalogo, 'secuencias': secuencias}


def ejecutar():
    raiz = validar_cluster()
    verificar()
    from core.instalacion_pg import instalar_vacio
    instalar_vacio()
    with connection.cursor() as c:
        c.execute('SELECT version()'); version = c.fetchone()[0]
        c.execute('SELECT COUNT(*) FROM django_migrations'); migraciones = c.fetchone()[0]
    instalacion = {'version': version, 'migraciones': migraciones}
    from django.core.management.base import CommandError
    try:
        instalar_vacio()
    except CommandError:
        pass
    else:
        raise AssertionError('La instalación no rechazó una base ya preparada.')
    rol_aplicacion()
    # La receta de ACL se ensaya con el propietario privado; sin DDL desde el rol web.
    bindir = Path(os.environ['VIDASYS_PG_BIN'])
    env = {k: v for k, v in os.environ.items() if not k.startswith(('PG', 'DB_'))}
    comun = ['-h', str(raiz / 'socket'), '-p', '55493', '-U', getpass.getuser()]
    subprocess.run([str(bindir / 'psql'), *comun, '-X', '-v', 'ON_ERROR_STOP=1',
        '-v', 'rol_web=vidasys_f93_app', '-v', 'base=vidasys_f91_test', '-d', 'vidasys_f91_test',
        '-f', str(Path(__file__).resolve().parents[1] / 'deploy/privilegios_web.sql')],
        check=True, env=env, stdout=subprocess.DEVNULL)
    f71 = escenario()
    from core.management.commands.auditar_destino_pg import inspeccionar
    auditoria = inspeccionar()
    assert auditoria['cuentas_simuladas'] > 0
    assert len(auditoria['bloqueantes']) == 1, auditoria['bloqueantes']
    assert 'simulación' in auditoria['bloqueantes'][0]
    connection.close()
    connection.settings_dict['USER'] = getpass.getuser()
    connection.ensure_connection()
    conn = psycopg2.connect(dbname='vidasys_f91_test', host=str(raiz / 'socket'), port='55493', user=getpass.getuser())
    conn.autocommit = True
    antes = _firma(conn)
    with conn.cursor() as c:
        c.execute('CREATE DATABASE vidasys_f95_restaurada')
    respaldo = raiz / 'respaldo-sintetico.dump'
    fd = os.open(respaldo, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600); os.close(fd)
    def run(nombre, *args):
        subprocess.run([str(bindir / nombre), *comun, *args], check=True, env=env, stdout=subprocess.DEVNULL)
    run('pg_dump', '--format=custom', '--no-owner', '--no-privileges', '--file', str(respaldo), 'vidasys_f91_test')
    subprocess.run([str(bindir / 'pg_restore'), '--list', str(respaldo)], check=True, stdout=subprocess.DEVNULL, env=env)
    run('pg_restore', '--exit-on-error', '--single-transaction', '--no-owner', '--no-privileges',
        '--dbname', 'vidasys_f95_restaurada', str(respaldo))
    destino = psycopg2.connect(dbname='vidasys_f95_restaurada', host=str(raiz / 'socket'), port='55493', user=getpass.getuser())
    try:
        with destino.cursor() as c:
            c.execute('SELECT current_database(),inet_server_addr()')
            assert c.fetchone() == ('vidasys_f95_restaurada', None)
        despues = _firma(destino)
        diferentes = [parte for parte in antes if antes[parte] != despues[parte]]
        if diferentes:
            print('Diagnóstico sin datos:', {'tablas': [t for t in antes['datos'] if antes['datos'][t] != despues['datos'].get(t)],
                'catalogos': [i for i in range(len(antes['catalogo'])) if antes['catalogo'][i] != despues['catalogo'][i]]})
            for i in range(len(antes['catalogo'])):
                if antes['catalogo'][i] != despues['catalogo'][i]:
                    print('Diferencias de definiciones:', list(set(antes['catalogo'][i])-set(despues['catalogo'][i]))[:2], list(set(despues['catalogo'][i])-set(antes['catalogo'][i]))[:2])
        assert not diferentes, 'La restauración difiere en: ' + ','.join(diferentes)
        with destino.cursor() as c:
            c.execute('CREATE TABLE ensayo_fallo_actualizacion(id bigint PRIMARY KEY)')
        destino.rollback()
        assert _firma(destino) == despues
    finally:
        destino.close()
    assert _firma(conn) == antes
    conn.close()
    informe = {'version': instalacion['version'], 'migraciones': instalacion['migraciones'],
        'pg_dump_pg_restore': 'APROBADO; custom, transacción única, destino nuevo independiente',
        'tablas_con_datos_iguales': len(antes['datos']), 'secuencias_iguales': len(antes['secuencias']),
        'constraints_indices_vistas_funciones_triggers': 'conservados; CHECK comparados con el parser PostgreSQL (casts de ARRAY normalizados)', 'rollback_DDL': 'APROBADO',
        'origen_conservado': True, 'auditoria_solo_lectura': auditoria,
        'F71': {k: f71[k] for k in ('resumen', 'conciliacion', 'comprobaciones', 'totales')},
        'respaldo': 'privado 0600; eliminado junto con el clúster sintético al terminar'}
    ruta = os.environ.get('VIDASYS_RECUPERACION_RESULTADO')
    if ruta: Path(ruta).write_text(json.dumps(informe, ensure_ascii=False, indent=2, default=str) + '\n')
    print(json.dumps(informe, ensure_ascii=False, default=str))
    return 0
