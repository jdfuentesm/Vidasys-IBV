# VidaSYS-IBV · Capacitación institucional 2027

## Arranque local

Requisitos. Python 3.12, dependencias de `requirements.txt` y la nómina privada suministrada por el Instituto. En la raíz del repositorio:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export F10_NOMINA_ARCHIVO=/ruta/privada/personal.json
python iniciar_demo_institucional.py --comprobar
python iniciar_demo_institucional.py
```

En PowerShell active `.venv\Scripts\Activate.ps1` y use
`$env:F10_NOMINA_ARCHIVO = 'C:\ruta\privada\personal.json'`. Abra
`http://127.0.0.1:8000/login/`. La consola indica el archivo privado con las
claves individuales. Distribuya cada clave por separado. Al detener el
proceso se pierden los cambios y al reiniciar se generan claves nuevas.
Ante un cierre abrupto, elimine el archivo temporal de claves del proceso
cerrado.

El proceso local escucha en loopback, utiliza SQLite en memoria, y trabaja con
fecha demostrativa 25 de marzo de 2027. La preparación de antecedentes usa
fechas de julio a diciembre de 2026. El perfil web usa la fecha real. Las
sesiones y cookies tienen nombres exclusivos.

### Nómina privada

El JSON incluye dos objetos. En `personal`, use los cinco identificadores
administrativos que aparecen abajo como claves y el nombre completo oficial
como valor. En `docentes`, use las claves `01` a `10` en el orden de la nómina
aprobada y el par `["Nombres", "Apellidos"]` como valor. Guarde el archivo
fuera del repositorio, de estáticos y de medios, con permisos de lectura
restringidos. La nómina se utiliza para los perfiles docentes y para la
identidad del personal en la sesión autenticada.

### Cuentas y permisos

| Cuenta | Función de capacitación |
|---|---|
| `demo-admin` | Administración del sistema, cuentas y operaciones autorizadas |
| `demo-directora` | Dirección, programación DEMO, autorizaciones y reportes |
| `demo-pastor` | Supervisión agregada institucional |
| `demo-secretaria-general` | Matrícula, cobros y operaciones de Secretaría |
| `demo-secretaria-local` | Mismos permisos de Secretaría, con registro de operaciones propio |
| `demo-doc-01` a `demo-doc-10` | Sesiones, asistencia, notas y solicitudes de sus cursos |
| `demo-2027-001` a `demo-2027-040` | Portal individual, recibos y resultados sujetos a solvencia |

Los dos docentes con funciones de Dirección o Pastor tienen cuentas separadas.
Los permisos y decisiones usan el rol de la cuenta activa. Los datos de
contacto de la capacitación usan `example.test` y el perfil web usa el
backend de correo sin entrega.

### Catálogo y programación

La fuente institucional es la transcripción de PEMSUN facilitada por el
Instituto. La referencia docente es un dato inicial de capacitación. Los
ciclos de esta tabla son **provisionales**. Los identificadores docentes
resuelven a la nómina privada.

| Código | Materia | Docente de referencia | Ciclo DEMO |
|---|---|---|---|
| DOCT-I | Doctrinas I | demo-doc-03 | 1 |
| PED-CR | Pedagogía Cristiana | demo-doc-02 | 2 |
| TEO-PA | Teología Pastoral | demo-doc-01 | 4 |
| AT-I | Antiguo Testamento I | demo-doc-04 | 1 |
| CTH | Costumbres y Tradiciones Hebreas | demo-doc-06 | 2 |
| LID | Liderazgo | demo-doc-10 | 1 |
| CHR-H | Cristianismo y sus Herejías | demo-doc-05 | 2 |
| DOCT-II | Doctrinas II | demo-doc-03 | 2 |
| AT-II | Antiguo Testamento II | demo-doc-04 | 2 |
| MET-EV | Metodologías de Evangelismo | demo-doc-09 | 2 |
| HERM | Hermenéutica | demo-doc-05 | 1 |
| HIC | Historia de la Iglesia Cristiana | demo-doc-06 | 1 |
| NT-I | Nuevo Testamento I | demo-doc-04 | 3 |
| TIP-CR | Tipologías de Cristo | demo-doc-07 | 3 |
| ET-REL | Ética y Relaciones | demo-doc-02 | 3 |
| DISC-ESP | Disciplinas Espirituales | demo-doc-08 | 1 |
| DOCT-III | Doctrinas III | demo-doc-03 | 3 |
| CONS-PA | Consejería Pastoral | demo-doc-02 | 4 |
| MIS | Misionología | demo-doc-09 | 3 |
| ORA-HOM | Oratoria y Homilética | demo-doc-02 | 4 |
| CRIST | Cristología | demo-doc-07 | 3 |
| DOCT-IV | Doctrinas IV | demo-doc-03 | 4 |
| NT-II | Nuevo Testamento II | demo-doc-04 | 4 |
| ROM | Romanos | demo-doc-08 | 4 |

1. Inicie sesión como Dirección y abra **Programación académica DEMO**.
2. Cree el ciclo con el año, intervalo y estado. Puede habilitar o deshabilitar un ciclo vacío. Programe los seis cursos con
   las materias compatibles, el docente y los horarios. La creación queda
   atribuida a la cuenta de Dirección en el registro de administración.
3. Configure el calendario financiero con el módulo existente antes de
   matricular. La cuenta docente programa las sesiones ordinarias desde
   **Mis cursos**. Dirección conserva la autorización de extraordinarias.
4. Use una cohorte nueva para practicar cambios. Las matrículas del escenario
   inicial conservan sus cursos, docentes y eventos. Actualmente el ciclo
   formativo pertenece a la materia y la oferta académica es única por ciclo
   y año. Cambiar el plan de materias entre períodos del mismo ciclo sin
   afectar el histórico requiere versionar el plan y la clave de período.
   Ese cambio estructural está pendiente de autorización.

### Prácticas sugeridas

- Compare los ciclos II y IV del primer semestre con los antecedentes I y III
  de 2026. Localice un curso finalizado y otro activo. Revise notas
  provisionales, aprobaciones y reprobaciones académicas y por inasistencia.
- Con un docente, revise asistencia justificada e injustificada, una sesión
  extraordinaria y una solicitud de corrección. Resuelva una solicitud
  pendiente con Dirección.
- Con Secretaría, use los registros de prueba para cobrar una obligación,
  emitir un recibo y solicitar una anulación. Recorra las cajas, egresos,
  donaciones y padrinazgos. Compare las coberturas futuras con las efectivas
  y las becas totales con las parciales.
- En Dirección, compare convenios vigentes, cumplidos e incumplidos con los
  resultados de caja y el reporte de auditoría. En el panel del Pastor
  revise los datos agregados. En el portal estudiantil, compare el acceso
  con y sin solvencia.
- Use **Imprimir** para comprobar la identificación en los documentos de
  VidaSYS. Las exportaciones CSV agregan una fila de identificación DEMO;
  los archivos de respaldo originales que se suben al sistema conservan
  su contenido.

## Plan de despliegue independiente

Ejecutar únicamente tras autorización de F10.3. El ensayo F10.2 usa un
PostgreSQL 17 local descartable.

1. Cree un proyecto Neon dedicado y un servicio Render independiente. Use
   la base `vidasys_demo_2027`, el rol limitado `vidasys_demo_2027_web` y un
   propietario de esquema separado. Use el endpoint directo de capacitación
   con TLS `verify-full`. Mantenga credenciales, clave Django, cookies y
   servicio separados de la instancia institucional.
2. Genere el esquema base en un PostgreSQL 17.12 descartable y vacío con el
   instalador local `core.instalacion_pg.instalar_vacio`. Exporte el esquema
   declarado y los metadatos Django de la base vacía, antes de sembrar
   cuentas. Revise el SQL, funciones, vistas, secuencias y restricciones.
   Aprovisione con el DDL aprobado de la base de capacitación nueva. La
   carga F10 carece de DDL, y el arranque carece de instalaciones o migraciones.
3. Aplique al rol web las ACL de `deploy/privilegios_web.sql` sobre la base
   de capacitación. Genere un token independiente de al menos 32 bytes
   aleatorios y calcule su SHA-256 hexadecimal. Como propietario, en un
   cliente privado con la base y host ya verificados, cree el marcador
   fuera del esquema de aplicación:

   ```sql
   CREATE SCHEMA vidasys_capacitacion;
   CREATE TABLE vidasys_capacitacion.identidad (
       sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$')
   );
   INSERT INTO vidasys_capacitacion.identidad VALUES (:'digest');
   GRANT USAGE ON SCHEMA vidasys_capacitacion TO vidasys_demo_2027_web;
   GRANT SELECT ON vidasys_capacitacion.identidad TO vidasys_demo_2027_web;
   ```

   `digest` es una variable de psql con el hash. Conserve el token en el
   almacén de secretos. El rol web debe carecer de permisos de escritura
   y propiedad de ese marcador y de permisos administrativos.
4. Use `DJANGO_SETTINGS_MODULE=config.settings_demo_institucional_pg`,
   `FINANCIERO_CALENDARIO_BACKEND=postgresql`, `DB_SSLMODE=verify-full`,
   `DB_HOST` y `F10_DB_HOST_AUTORIZADO` con el mismo host dedicado,
   `F10_IDENTIDAD_DESTINO` con el token, y `F10_NOMINA_ARCHIVO` con la ruta
   al archivo secreto de Render. Use CA legible en Linux, hosts y orígenes
   HTTPS explícitos, y las credenciales y `SECRET_KEY` privadas del
   ambiente. Use `PORT` de Render, `WEB_CONCURRENCY=1` y configure la
   confianza en proxy de acuerdo con el servicio independiente.
5. Desde un proceso privado con el perfil anterior, ejecute
   `python manage.py inicializar_demo_institucional --confirmar-destino-demo --credenciales /ruta/privada/claves.json`.
   La carga valida la identidad de conexión, adquiere un bloqueo transaccional
   y exige todas las tablas de aplicación vacías. Escribe las claves en un
   archivo nuevo protegido. El rol web requiere cambio de contraseña al
   primer acceso. Ejecute `python manage.py verificar_demo_institucional`.
6. Configure Render con build
   `pip install -r requirements-deploy.txt && sh deploy/build.sh`,
   arranque `sh deploy/start.sh` y health check `/healthz/`. El arranque
   comprueba el destino y la carga antes de iniciar Gunicorn. Despliegue
   manualmente y valide persistencia y los seis roles.

La carga PostgreSQL incluye el catálogo, el personal, los 40 estudiantes,
los cursos, las matrículas, las sesiones planificadas y las obligaciones
emitidas por matrícula. Los antecedentes y las transacciones históricas
del escenario local quedan pendientes para la web. Antes de la aceptación
de F10.3, defina el guion web según la fecha de práctica y ejecútelo con
los servicios y las cuentas autorizadas. PostgreSQL calcula fechas y
solvencia en el motor y usa la fecha real.

### Reinicio privado

Detenga el servicio de capacitación en una ventana aprobada. Compruebe el
proyecto, host, nombre de base, rol, certificado y marcador. Tome la
instantánea privada acordada para conservar el estado de práctica. Prepare
un destino de capacitación nuevo, con propietario separado, marcador nuevo
y credenciales nuevas, y repita la verificación y la carga inicial. Cambie
las variables del servicio de capacitación solo después de verificar el
nuevo destino. Retire el anterior únicamente con autorización explícita
del responsable, después de comprobar la aceptación y la retención.
VidaSYS carece de operación web de reinicio.
