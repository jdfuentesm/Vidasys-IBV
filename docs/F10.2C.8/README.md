# F10.2C.8 · Migración inicial y continuidad institucional

[Informe institucional de Servicio Social ESIT](informe-institucional.md) · [Guion de aceptación F10.2C.9](guion-aceptacion-F102C9.md) · [Pruebas y capturas](../evidencias/F102C8/README.md)

## Diagnóstico y arquitectura

La base verificada es 6f02fadb18296a62ea9bed197a6e84848c67f7fe. El expediente y su código permanente ya existían. El historial ordinario se obtenía de matrículas, cursos, sesiones y evaluaciones. La matrícula repetida omitía aprobaciones de ofertas anteriores. La emisión de derechos exigía un ciclo IV finalizado y sus seis materias aprobadas. Las obligaciones estaban ligadas a una matrícula con vencimiento obligatorio.

- **INC-025 e INC-026.** Los antecedentes son intentos por expediente, materia, ciclo, período e intento. El resultado documentado y el reconocimiento certificado se validan por separado. La corrección de un antecedente validado requiere Dirección y deja auditoría. La comparación con la fórmula vigente advierte diferencias. La nota histórica se consigna tal como consta en su respaldo. El Excel usa las claves existentes, tiene límite de 1 MiB y 300 filas, y comprueba estructura, fórmulas, vínculos externos, errores y duplicados. La vista previa y su confirmación son dos operaciones. La confirmación se serializa por lote y expediente y se puede repetir sin duplicar efectos.
- **INC-027.** Se reutiliza la obligación normal para cobrar, emitir recibos y consultar solvencia. Una obligación inicial tiene titular directo y respaldo en la solicitud autorizada. La autorización no crea movimientos de caja. La fecha de origen se conserva si consta. La obligación utiliza la fecha de emisión real, con el período y el vencimiento originales registrados por separado. El vencimiento documentado interviene en la solvencia canónica. Un vencimiento ausente conserva el cargo cobrable sin bloquear solvencia. Se aplican las condiciones de cobro del concepto existente.
- **INC-028.** La matrícula reconoce aprobaciones históricas válidas al repetir un plan y exige una autorización de Dirección por período cuando hay resultados pendientes anteriores. Se firma el alcance revisado y el servicio comprueba su vigencia antes de guardar. La recuperación se tramita mediante una oferta ordinaria del ciclo de origen. La graduación suma materias distintas del catálogo oficial de I a III y conserva las comprobaciones de ciclo IV. La emisión de derechos de USD 50 es explícita y única por estudiante.
- **INC-029.** Las altas, importaciones, revisiones, correcciones, decisiones y emisiones quedan registradas con actor, estado, revisión y valores relevantes. Los documentos y observaciones quedan en las fichas institucionales. Los reportes distinguen la procedencia y la nómina privada se carga únicamente en los arranques de capacitación.

### Permisos

| Rol | Antecedentes | Saldos iniciales | Continuidad y graduación |
|---|---|---|---|
| Secretaría | Registrar y corregir pendientes, consultar revisión | Registrar y corregir pendientes, cobrar por el flujo ordinario | Matricular conforme a la decisión vigente |
| Dirección | Validar, pedir correcciones, rechazar y corregir validados con fundamento | Autorizar o rechazar y pedir corrección | Resolver continuidad, evaluar y emitir derechos |
| Administración | Preparar y confirmar lotes, consultar resultados | Consultar y cobrar con sus permisos financieros existentes | Consultar el expediente y brindar soporte |
| Docencia | Consultas de los cursos propios por las vías existentes | Sin acceso a incorporación | Acciones propias de curso |
| Estudiante | Solo su historial validado, sujeto a solvencia | Solo su estado de cuenta | Sin escritura |

El reporte de calificaciones muestra antecedentes validados en la selección institucional sin filtros de curso, ciclo operativo ni fechas. Esos filtros se refieren a operaciones nativas y el período histórico se muestra en el expediente y en las filas históricas. El promedio del expediente describe intentos históricos con nota registrada. Los reconocimientos cuentan para el avance, con una contribución máxima por materia. Una trayectoria con pendientes conserva esas materias aunque exista autorización para continuar.

### Archivos y esquema

- Academia. Servicios, vistas, navegación y reportes en academico, core, reportes y templates. Las migraciones académicas 0007 a 0009 incorporan antecedentes, decisiones y lotes.
- Finanzas. Servicios y formularios de saldos, adaptación del cobro, cuenta y reportes en financiero y reportes. Las migraciones 0012 y 0013 incorporan el saldo inicial y amplían el origen de las obligaciones. Los SQL 27 y 28 amplían la función canónica y la vista conservando sus firmas.
- Instalación y pruebas. Cambios en deploy/privilegios_web.sql, instaladores aislados, auditoría de destino y verificadores. La batería dirigida está en academico/test_antecedentes.py.
- Capacitación. La modalidad local usa demo_institucional/continuidad.py y el argumento --continuidad de iniciar_demo_institucional.py. Los comandos sin argumentos y --limpia conservan sus propios escenarios.

## Actualización local en Windows 11

Ejecute en PowerShell desde su copia del repositorio. El archivo Excel debe ser una ruta nueva. El arranque en memoria genera claves nuevas en cada ejecución.

    Set-Location C:\Proyectos\vidasys-ibv
    git status --short
    git fetch origin refs/heads/fase-10-demo-institucional:refs/remotes/origin/fase-10-demo-institucional
    git switch fase-10-demo-institucional
    git merge --ff-only origin/fase-10-demo-institucional
    git log -1 --format='%H %s'
    if (-not (Test-Path .\.venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
    $python = '.\.venv\Scripts\python.exe'
    & $python -m pip install -r requirements.txt
    $privado = Join-Path $env:LOCALAPPDATA 'VidaSYS-Demo-Privado'
    $env:F10_NOMINA_ARCHIVO = Join-Path $privado 'personal.json'
    & $python .\iniciar_demo_institucional.py --continuidad --comprobar
    $excel = Join-Path $privado ('antecedentes-ficticios-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.xlsx')
    & $python .\iniciar_demo_institucional.py --continuidad --fin-academico 2027-06-04 --antecedentes-excel $excel

Abra http://127.0.0.1:8000/login/. Importe el Excel desde Administración. El servidor indica la ruta local del archivo temporal con credenciales. Consulte una cuenta a la vez desde una terminal privada. [Procedimiento de credenciales DEMO](../despliegue/F102B_Windows.md)

### PostgreSQL aislado

La instalación de una base vacía utiliza el instalador PostgreSQL 17 existente. Para ensayar una actualización parta de un respaldo restaurado del commit base en un destino aislado. El propietario DDL aplica las migraciones, verifica la conservación de datos y revisa las concesiones. Ejecute el archivo de privilegios únicamente contra ese destino autorizado con su rol web de prueba. Los comandos pueden ejecutarse en PowerShell con las variables de conexión de **ese destino local** ya configuradas.

    pg_dump --format=custom --file .\respaldo-f102c8-previo.dump $env:C8_BASE_LOCAL
    pg_restore --exit-on-error --dbname $env:C8_BASE_RESTAURADA .\respaldo-f102c8-previo.dump
    & $python .\manage.py migrate --plan
    & $python .\manage.py migrate
    psql -X -v ON_ERROR_STOP=1 -v "rol_web=$env:C8_ROL_WEB_LOCAL" -v "base=$env:C8_BASE_RESTAURADA" -d $env:C8_BASE_RESTAURADA -f .\deploy\privilegios_web.sql

Apunte la configuración Django de migración a la base restaurada, con el rol propietario. El archivo de concesiones ajusta todas las autorizaciones del rol web, por lo que corresponde revisar previamente su ACL. Luego valide con el rol web, compare el histórico con el respaldo y compruebe saldos, recibos y solvencia. Para revertir un ensayo use el respaldo previo y la revisión de código correspondiente en una base separada. La migración que amplía la obligación no permite una reversión automática que pueda perder saldos incorporados.

## Límites de esta fase

La aceptación del recorrido manual F10.2C.9 queda pendiente del propietario. El catálogo aplicable es el oficial de seis materias por ciclo, y la recuperación usa una oferta ordinaria. La emisión de derechos mantiene las condiciones de cobro del concepto vigente. Las fechas de ofertas futuras se configuran con el flujo institucional. La modalidad de continuidad usa el alta y vínculo manual existentes de las cuentas estudiantiles.
