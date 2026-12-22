# F10.2C.10 · Integridad académica y financiera

Base auditada: 2b7e1dd75b65699f763c2b08dc9247015d202d2d. Rama autorizada: fase-10-demo-institucional.

[Informe institucional de Servicio Social ESIT](informe-institucional.md) · [Evidencias y resultados](../evidencias/F102C10/README.md)

## Reproducción en la base

- Tres solicitudes al mismo identificador de ciclo reutilizaron la matrícula. Ofertas del mismo ciclo formativo con identificadores distintos permitían nuevas matrículas.
- Las secuencias II→IV e IV→II crearon dos matrículas ordinarias en el mismo semestre. En la primera secuencia se contabilizaron doce obligaciones por USD 110.
- La validación de antecedentes era individual. En los casos con ciertas combinaciones de antecedentes reprobados o pendientes, el servicio ya podía pedir autorización de continuidad. Ese control era independiente del semestre y no representaba una trayectoria completa.

## Corrección

| Incidencia | Control |
|---|---|
| INC-030 | Dirección revisa por lote, por estudiante o individualmente. La selección y las revisiones están firmadas y se confirma una cantidad exacta. Las diferencias con la regla vigente pasan a revisión individual. Un identificador de operación permite el reintento sin repetir los efectos. |
| INC-031 | Listado, expediente, matrícula, ficha y portal muestran la trayectoria y el avance por materias distintas. El año académico es I para los ciclos I–II y II para III–IV. El portal conserva acceso por identidad y solvencia. |
| INC-032 | La clave derivada de la fecha de inicio es AAAA-01 para enero a junio y AAAA-02 para julio a diciembre. La segunda ventana comprende las ofertas de agosto y las ofertas históricas de julio. El calendario financiero vigente debe corresponder a la misma ventana. |
| INC-033 | La trayectoria determina el primer ciclo pendiente y los casos de continuidad o recuperación. Cada autorización tiene ciclo de destino y materias pendientes. Secretaría confirma únicamente las ofertas aplicables. |

La transacción bloquea el expediente y protege la reserva de matrícula, inscripciones y cargos. PostgreSQL y SQLite aplican una unicidad por estudiante y semestre para matrículas activas. La identidad semestral se verifica con el ciclo de origen y queda protegida contra cambios de calendario que la moverían. Si existe un registro inactivo o anulado en el mismo semestre, el servicio remite a revisar el expediente y conserva sus obligaciones y movimientos. Una nueva matrícula en otro semestre puede registrarse si corresponde académicamente.

La recuperación autorizada usa la oferta ordinaria del ciclo de origen y conserva las materias ya aprobadas. El recorrido de recuperación inscribe solo las materias pendientes cuando las demás ya se aprobaron. Se emiten las obligaciones ordinarias del semestre según sus tarifas vigentes. Se mantiene una sola matrícula ordinaria por semestre y se conservan los saldos históricos y derechos de graduación como conceptos independientes.

La migración 0010 añade la clave semestral y activa la restricción. La migración 0011 vincula las nuevas importaciones con sus filas y crea el registro de validaciones colectivas. Los lotes ya importados antes de esta fase conservaron sus filas sin vínculo de lote en el esquema anterior. Esos antecedentes siguen disponibles para autorizar por estudiante o individualmente.

### Permisos

| Rol | Acceso |
|---|---|
| Dirección | Validar antecedentes individual y colectivamente, revisar continuidad, autorizar recuperación y evaluar graduación. |
| Secretaría | Registrar antecedentes pendientes, revisar trayectoria, confirmar la matrícula y cobrar por los mecanismos vigentes. |
| Administración | Importar, consultar resultados y apoyar el diagnóstico. Las acciones de Dirección conservan su permiso propio. |
| Docentes | Consultar sus cursos y operar asistencia, calificaciones y cierres dentro de su ámbito. |
| Estudiantes | Consultar su trayectoria y resultados según identidad y solvencia. |

## Diagnóstico y regularización controlada

Ejecute el comando con la conexión preparada para un destino aislado. El informe identifica matrículas activas o históricas dentro del mismo semestre, ciclos asociados, inscripciones, obligaciones, importes, pagos, recibos, calificaciones y asistencias. Trate el informe como información interna.

    python manage.py diagnosticar_matriculas

Si el preflight de la migración encuentra varias matrículas activas, detiene la actualización y muestra los identificadores afectados. La corrección institucional debe partir de un respaldo restaurado. Administración verifica identidad, período y programación. Dirección revisa los resultados, la asistencia y el registro académico que corresponde conservar. Finanzas concilia obligaciones, pagos y recibos. Documente el expediente, la decisión, las referencias de los movimientos y la aprobación de responsables. Ensaye la regularización sobre una copia y compare los valores anteriores y posteriores antes de aprobarla. El código de esta fase no ejecuta una regularización automática.

### Instalación y actualización PostgreSQL

Use PostgreSQL 17 local o un destino de pruebas autorizado. El instalador para base vacía aplica las migraciones. Para comprobar una actualización, restaure primero el respaldo del commit base a una base aislada. Ejecute el diagnóstico antes de aplicar la migración. Ejecute las concesiones con el propietario DDL y confirme que el rol web pueda consultar y operar sin DDL.

    & $python .\manage.py diagnosticar_matriculas
    & $python .\manage.py migrate --plan
    & $python .\manage.py migrate
    psql -X -v ON_ERROR_STOP=1 -v "rol_web=$env:C10_ROL_WEB_LOCAL" -v "base=$env:C10_BASE_LOCAL" -d $env:C10_BASE_LOCAL -f .\deploy\privilegios_web.sql

Revise las variables de conexión de la aplicación y psql antes de ejecutar los comandos. Para revertir un ensayo use el respaldo y el código correspondientes en una base separada. La migración semestral protege las operaciones posteriores con cambios de esquema y carece de una reversión automática.

## Windows 11 y DEMO de continuidad

En PowerShell, desde la copia local de VidaSYS-IBV:

    Set-Location C:\Proyectos\vidasys-ibv
    git status --short
    git fetch origin refs/heads/fase-10-demo-institucional:refs/remotes/origin/fase-10-demo-institucional
    git switch fase-10-demo-institucional
    git merge --ff-only origin/fase-10-demo-institucional
    git log -1 --format='%H %s'
    $python = '.\.venv\Scripts\python.exe'
    & $python -m pip install -r requirements.txt
    $privado = Join-Path $env:LOCALAPPDATA 'VidaSYS-Demo-Privado'
    $env:F10_NOMINA_ARCHIVO = Join-Path $privado 'personal.json'
    & $python .\iniciar_demo_institucional.py --continuidad --comprobar
    $excel = Join-Path $privado ('antecedentes-ficticios-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.xlsx')
    & $python .\iniciar_demo_institucional.py --continuidad --antecedentes-excel $excel

Abra http://127.0.0.1:8000/login/ y use las claves temporales privadas del arranque. Administración importa el Excel. Dirección abre el lote en **Incorporación de antecedentes**, revisa cada estudiante y confirma los 119 registros. Revise luego la incorporación de Andrés a ciclo IV con el antecedente faltante. Registre la autorización si corresponde y conserve la materia pendiente. Secretaría puede matricular las cinco personas de II y las cinco de IV. Controle los reintentos, el estado de cuenta y la ficha.

Incorpore manualmente USD 30 para Samuel Rivera y USD 20 para Gabriel Flores con respaldo ficticio del período 2026-2. Use el concepto Mensualidad y una referencia de prueba distinta para cada persona. Dirección autoriza ambos saldos. El control antes de cualquier cobro es 10 matrículas, 60 inscripciones, 60 obligaciones ordinarias por USD 550, dos saldos anteriores por USD 50 y USD 600 por cobrar. La caja registra USD 0 en ingresos efectivos. [Guion previo de aceptación](../F10.2C.8/guion-aceptacion-F102C9.md)

La validación técnica no sustituye la aceptación manual institucional en Windows 11.
