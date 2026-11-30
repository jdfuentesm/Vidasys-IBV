# F9.5 — Preparación productiva (no autoriza despliegue)

F9.3/F9.4 publicado: `fe85806d9f4374390897fad73a7b22d7084e486b`.
Esta entrega prepara configuración y procedimientos. No conecta a Neon ni modifica
ninguna base existente. Las evidencias sintéticas están en `docs/evidencias/F95/`.

## Arquitectura y límites

Recomendación inicial: **Render Web Service gratuito + Neon PostgreSQL 17 independiente**,
una instancia y un worker Gunicorn. Usar `render.production.yaml` como plantilla revisada,
no aplicar automáticamente ni reemplazar el servicio actual sin autorización. Sigue
`autoDeploy: false`. Alternativas: un contenedor en un host institucional existente o
un VPS pequeño; no se presume que otros proveedores ofrezcan gratuidad permanente.

Antes de crear/contratar: verificar precios y cuotas vigentes en los proveedores:
https://render.com/docs/free y https://neon.com/docs/introduction/pro-plans . No se
certifican tarifas ni cuotas consultadas en vivo en esta entrega. Verificar suspensión
por inactividad, arranque en frío, memoria/CPU, horas mensuales, transferencia, tamaño de
BD, conexiones, suspensión del cómputo y retención de respaldos. Render gratuito puede
suspenderse: no es una garantía de disponibilidad institucional. Puede no ofrecer shell
interactiva o tareas únicas gratuitas; ejecutar las tareas del operador desde su equipo
privado, no construir endpoints administrativos ni sembrar cuentas durante el build.

El filesystem web es efímero: WhiteNoise se reconstruye en cada versión; sesiones,
calendario, recibos y datos financieros están en PostgreSQL. No se guardan recibos,
respaldos ni archivos personales en el contenedor. No se requiere disco web persistente
para los flujos actuales. Los backups externos deben descargarse y guardarse cifrados
con control de acceso y retención acordada; una copia en `/tmp` no es un respaldo externo.

## Configuración segura

- `config.settings_production`: DEBUG=False, clave aleatoria explícita, hosts concretos,
  CSRF HTTPS, cookies Secure/HttpOnly/SameSite=Lax, DENY, nosniff, referrer same-origin,
  COOP same-origin, redirección HTTPS y HSTS de una hora.
- Variables requeridas **en el proceso**, sin fallback a credenciales de `.env`:
  `DJANGO_SETTINGS_MODULE`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`,
  `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
- Variables de plataforma: `DB_SSLMODE=verify-full`, `DB_SSLROOTCERT` (CA del sistema o
  proveedor), `FINANCIERO_CALENDARIO_BACKEND=postgresql`, `TRUST_PROXY_HTTPS`,
  `PROXY_ALLOWED_IPS`, `WEB_CONCURRENCY=1`, `PORT`; opcional `STATIC_ROOT`,
  `DB_CONN_MAX_AGE`, `LOGIN_RATE_DIRECTORY`, `SECURE_HSTS_SECONDS`.
- TLS PostgreSQL verifica certificado y hostname. Usar el hostname Neon, no su IP.
  Usar endpoint directo para DDL/pg_dump; confirmar límites y comportamiento antes de
  cambiar ejecución al endpoint pooler. Zona de sesión SQL y Django: America/El_Salvador.
- Proxy: activar `TRUST_PROXY_HTTPS=True` y `PROXY_ALLOWED_IPS=*` **solo** si Render
  sobrescribe X-Forwarded-Proto y el backend es privado. Fuera de Render usar IPs
  concretas del proxy; no aceptar cabeceras HTTPS de clientes directos.
- Contraseñas: mínimo productivo 12 caracteres, validadores Django de similitud,
  contraseñas comunes y numéricas. Cuentas temporales deben cambiar clave antes de operar.
  Logout ahora es POST + CSRF en ambos formularios, sin JavaScript.
- Limitación de login y admin/login: 10 intentos por identificador y 120 por IP cada
  cinco minutos, incluyendo accesos exitosos; archivo privado con HMAC, bloqueo flock
  entre workers y vencimiento fijo, sin claves/identificadores en texto. No usa
  X-Forwarded-For no verificado; detrás del proxy el límite IP puede ser compartido.
  Reiniciar/reemplazar el contenedor reinicia el contador: no es un bloqueo persistente.
  Varias instancias necesitarían un limitador distribuido/proxy antes de escalar.
  Fallo del almacén bloquea acceso con 503; revisar permisos antes de publicar.
- Logs de aplicación: clase de error/nivel/estado, sin SQL, traceback, datos o URLs.
  Gunicorn registra solo método/código/duración. Logs de plataforma/proxy deben revisarse
  aparte: no están bajo control de Django. No activar DEBUG ni imprimir variables para
  investigar errores; reproducir con datos ficticios en aislamiento.
- Respuestas dinámicas no-store/private. Health GET/HEAD `/healthz/` solo devuelve
  ok/unavailable, 503 si no hay BD/funciones; no expone identidad ni credenciales.

`check --deploy --fail-level WARNING` pasa con **tres excepciones expresas**, no ocultas:
`security.W005` y `security.W021`: no se fuerzan subdominios ni preload en dominio ajeno;
`mail.E001`: correo deliberadamente deshabilitado mediante dummy, sin SMTP ficticio ni
backend de consola. No hay recuperación por email: Administración restablece mediante
el flujo institucional existente. Antes de requerir email, configurar proveedor seguro
y retirar esa excepción. No hay certificación de seguridad absoluta ni pentest externo.

## Preparación del destino y credenciales separadas

Tres responsabilidades: administrador del proveedor crea BD/roles; propietario DDL
instala/actualiza; rol web ejecuta sin propiedad, CREATE ni privilegios administrativos.
No reutilizar la credencial propietaria en el servicio web. `config.settings_migration`
se usa **solo** en el proceso privado del operador con credencial DDL; no en Gunicorn.
Los perfiles demo y simulación se conservan y no son perfiles de producción.
La protección demo contra migrate/flush/test permanece intacta.

Crear rol web sin superusuario/CREATEDB/CREATEROLE/replicación/BYPASSRLS ni pertenencia al
propietario. Fijar contraseña con `\password` en psql privado o almacén del proveedor,
nunca en SQL versionado/argumentos de terminal. Revisar PUBLIC, roles heredados y ACL.
La receta `deploy/privilegios_web.sql` se probó sobre la base sintética y F7.1 completo.
Concede DML y secuencias necesarios; excluye DDL/TRUNCATE, escritura de django_migrations
y modificación/borrado del log administrativo. No pretende sustituir una revisión de
ACL del destino. Las autorizaciones de los seis roles siguen en el servidor, intactas.

### 1. Inspección previa, solo con autorización futura

Con variables de **ejecución** cargadas de forma segura (sin guardar secretos en Git):

```sh
python manage.py auditar_destino_pg --exigir-listo --settings=config.settings_production
```

Solo catálogo/contadores en transacción READ ONLY, con timeout; sin DDL ni reparación.
Comprueba PG17, rol/TLS, tablas/columnas/nulabilidad/FK/unicidades, nombres de constraints,
función SQL25, marcador de SQL26, columna generada e historial de migraciones. Detecta
cuentas `sim-`/`demo-` y bloquea inicio; no garantiza reconocer otras cuentas ficticias.
Las huellas no imprimen filas ni identidades. **No prueba equivalencia completa de
CHECK/índices/triggers**: completar comparación con `pg_dump --schema-only --no-owner
--no-privileges` y el esquema ensayado; guardar ese DDL privadamente, no en Git.
Si falta historial Django, hay objetos externos o versiones distintas, detener la
actualización: no usar --fake/--fake-initial basándose en que una tabla existe.

### 2a. Instalación desde cero: exclusivamente BD NUEVA vacía

Tras aprobar su identidad y usar variables DDL en un proceso privado:

```sh
export DJANGO_SETTINGS_MODULE=config.settings_migration
python manage.py preparar_instalacion_pg --base-esperada "$DB_NAME" --confirmar-base-nueva
```

Crea el esquema declarado de tablas históricas **solo aquí**, aplica 27 migraciones
Django reales y funciones/vistas, en una transacción. Aborta si la base ya tiene objetos
(incluidas funciones o tipos). No carga simulación ni cuentas. SQL de restricciones y
recalcular demo se usa como definición declarada de esta base nueva, no como sustituto
de funciones/triggers institucionales existentes. El esquema original no versionado
no se presume equivalente. Segunda ejecución rechazada sin cambios, probado en PG17.

En instalación limpia todas las migraciones (incluida 0006) preceden a SQL25 → vistas
16/17/14 → SQL26: las tablas F6 ya existen. El script15 solo establece el contrato
inicial antes de reemplazarlo por SQL25; nunca debe quedar como función final.

### 2b. Actualización de base existente: NO utilizar inicializadores

Ventana sin escrituras, inspección/DDL comparados y respaldo restaurado en aislamiento.
La ruta comprobada F9.3 es desde F6/F9.2 compatible: tablas F6 presentes y migraciones
hasta financiero0005 registradas, sin otros pendientes inesperados.
En terminal privada con servicio psql DDL y credenciales fuera de argumentos/Git:

```sh
psql 'service=vidasys_ddl' -X -v ON_ERROR_STOP=1 -1 -f database/scripts/25_solvencia_canonica_f91.sql -f database/scripts/26_resumen_saldo_anuladas_f93.sql
export DJANGO_SETTINGS_MODULE=config.settings_migration
python manage.py migrate financiero 0006_declaracion_incumplimiento --plan
python manage.py migrate financiero 0006_declaracion_incumplimiento --noinput
```

Orden de actualización: **SQL25 → SQL26 → 0006**. SQL26 exige las vistas17/14 previas;
0006 solo modifica revision_convenio. No ejecutar migraciones globales ni SQL históricos
adicionales sobre una base desconocida. Si hay varios cambios pendientes, preparar y
ensayar otro plan explícito. La fase SQL usa una transacción y la migración su propia
transacción: si falla entre fases, mantener escrituras detenidas e investigar, sin
reversión automática a solvencia antigua incompatible con F6.

Con rol/BD ya creados y revisados, aplicar permisos del rol de ejecución:

```sh
psql 'service=vidasys_ddl' -X -v ON_ERROR_STOP=1 -v rol_web=vidasys_web -v base=NOMBRE_BASE_APROBADA -f deploy/privilegios_web.sql
```

Volver a variables del rol web, ejecutar inspección de solo lectura y confirmar datos,
historial, solvencia y permisos. No alojar credenciales DDL en Render.

## Respaldo, restauración y recuperación

Usar herramientas PostgreSQL17 compatibles. `PGSERVICE`/pg_service.conf + pgpass privado
(0600 Linux; ACL de usuario en Windows) o el almacén seguro del operador; no URL con clave.
No guardar dumps, pgpass ni configuración del proveedor en Git o filesystem web efímero.

```sh
# Servicio de solo lectura/respaldo o propietario controlado; escrituras detenidas.
pg_dump 'service=vidasys_respaldo' --format=custom --no-owner --no-privileges --file=/RUTA_PRIVADA/previo.dump
pg_restore --list /RUTA_PRIVADA/previo.dump
# Crear antes un destino NUEVO independiente autorizado; nunca --clean sobre el origen.
pg_restore --dbname='service=vidasys_recuperacion_nueva' --exit-on-error --single-transaction --no-owner --no-privileges /RUTA_PRIVADA/previo.dump
```

Registrar SHA256 (`sha256sum` Linux / `Get-FileHash -Algorithm SHA256` Windows), versión,
commit, hora institucional y controles de acceso. Exportar roles/ACL por separado sin
contraseñas (el dump no los incluye) y reaplicar los permisos revisados. Verificar tablas,
secuencias, constraints, auditorías, recibos, saldos y transacciones, antes de redirigir
tráfico. La restauración NO debe reactivar usuarios de simulación en producción.

Ensayo repetible, sin destino configurable, solo Linux/WSL y usuario no-root:

```sh
python herramientas/probar_solvencia_pg.py --postgres-bin /RUTA/PG17/bin --recuperacion
```

Crea clúster privado con nonce y sockets sin TCP, instala desde cero, aplica ACL,
genera F7.1, crea custom dump privado, restaura en otra BD NUEVA, compara todas las
filas y secuencias, índices, vistas, funciones, triggers y restricciones. Los CHECK
se comparan tras parseo PostgreSQL en tablas TEMP para normalizar casts de ARRAY que
pg_dump vuelve a parsear; no se cambian las restricciones originales. También comprueba
rollback DDL y conservación del origen. No replica F9.4 ni sus carreras innecesariamente.
El backup sintético y clúster se eliminan al terminar; no es un backup productivo externo.

Ante fallo antes del commit DDL: rollback y verificar. Ante fallo posterior: no abrir
escrituras; conservar versión anterior y estado actual, diagnosticar. Si ya hubo nuevas
operaciones, NO restaurar a ciegas ni borrar historial: respaldar el estado nuevo,
conciliar y autorizar recuperación a base nueva y corte controlado. Volver de código
no revierte decisiones académicas/financieras. Frecuencia y retención de respaldos,
responsable y prueba periódica de restauración deben acordarse antes de usar datos reales.

## Pasos del responsable para desplegar después de aprobar

1. Autorizar push F9.5, elegir dominio/proveedor y confirmar condiciones gratuitas y
   PostgreSQL17. Crear proyecto/BD **independiente** y roles; ningún paso se ejecutó aquí.
2. Actualizar checkout privado, Python3.12 e instalar `pip install -r requirements-deploy.txt`.
   Cargar las variables anteriores mediante almacén del proveedor/terminal privada.
3. Autorizar inspección previa. Elegir **solo una** ruta 2a o 2b, respaldar/restaurar y
   verificar permisos. Si el destino histórico no coincide, detener, no improvisar DDL.
4. Cambiar al rol web y `DJANGO_SETTINGS_MODULE=config.settings_production`.
   En terminal privada crear la primera cuenta, solo si no hay usuarios:

   ```sh
   python manage.py crear_administrador_inicial --numero IDENTIFICADOR_PRIVADO --correo CORREO_INSTITUCIONAL
   ```

   Pide clave dos veces sin eco; valida política, registra auditoría, crea ADMINISTRADOR
   sin superusuario/staff y exige cambio. Después usar `/usuarios/` para las demás
   cuentas y vincular estudiantes/docentes. No importar usuarios F7.1, fixtures ni claves
   de demostración. Revisar manualmente cualquier cuenta preexistente autorizada.
5. Crear/reconfigurar servicio Render manualmente con plantilla `render.production.yaml`,
   rama autorizada y autoDeploy desactivado. Variables **solo de ejecución**, nunca DDL.
   Build: `pip install -r requirements-deploy.txt && sh deploy/build.sh`.
   Inicio: `sh deploy/start.sh` (check deploy, inspección READ ONLY, collectstatic,
   Gunicorn23). No migra ni siembra. WhiteNoise usa manifiesto comprimido.
6. Confirmar proxy HTTPS privado y certificado válido. Verificar `/healthz/`, login,
   logout POST, estáticos, errores genéricos y permisos por los seis roles con cuentas
   de prueba expresamente autorizadas. Comprobar recuperación de clave institucional,
   límites de acceso, recibos y conservación de cifras. Aceptación con usuarios reales
   sigue pendiente; no se declara accesibilidad total ni certificación productiva.

En Windows, desde PowerShell del checkout actualizado:

```powershell
git switch semana-9-rutas-calificaciones
git pull --ff-only origin semana-9-rutas-calificaciones
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-deploy.txt
# Cargar variables/servicios privados sin poner claves literales en el historial.
# $env:DJANGO_SETTINGS_MODULE = 'config.settings_production'
# python manage.py auditar_destino_pg --exigir-listo
```

Las tareas PG de instalación/backup deben autorizarse para el destino concreto.
El lanzador LAN F7.1 y sus guardas SQLite no se modifican; no usarlo como servidor web.

## Resultado de esta preparación

826 pruebas SQLite aprobadas, incluidas 21 nuevas de seguridad; check y diff check
correctos. Gunicorn/WhiteNoise probados en loopback. PG17.12: instalación de 27
migraciones, receta de ACL con F7.1, 57 tablas y 55 secuencias restauradas sin pérdida,
619 comprobaciones conciliadas. La primera regresión señaló cinco aserciones antiguas
de formularios; se ajustaron al contenido operativo por el logout POST y la regresión
final pasó íntegra. No se alteraron modelos, migraciones ni servicios institucionales.

Si se reutiliza el servicio antiguo de demo, **retirar `VIDASYS_DEMO` y `ENSAYO_ACTIVO`**
del proceso productivo y cambiar sus credenciales por el rol web limitado; no basta
con cambiar DJANGO_SETTINGS_MODULE. Esto debe ocurrir solo durante el despliegue
posteriormente autorizado, nunca contra la demo o Neon desde esta preparación.
