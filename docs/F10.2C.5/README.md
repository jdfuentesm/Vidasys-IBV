# F10.2C.5 — Administración académica e identidad institucional

## Diagnóstico y solución

| Incidencia | Causa verificada en `c52d5a0` | Solución |
|---|---|---|
| INC-013 | El alta del expediente ya usaba el correlativo anual y la reserva. El formulario de matrícula semestral todavía exigía un número manual. | El alta conserva el código permanente `IBV-AAAA-NNNN`, con el año efectivo del registro. La interfaz asigna automáticamente una referencia interna distinta al crear la matrícula semestral. Los reintentos conservan la misma matrícula y su código. |
| INC-014 | Los reportes usaban encabezados separados, una impresión académica fija en A4 horizontal y una marca de VidaSYS en la impresión financiera. | Los reportes académicos, financieros y de supervisión reutilizan el escudo institucional, nombre, título y momento de generación. Se conservan alcance, filtros, estudiante, período, ciclo y totales según cada reporte. |
| INC-015 | El catálogo institucional permitía listar y crear materias. Carecía de búsqueda y edición, y su ciclo de vida estaba en otra pantalla. | Administración puede buscar, crear, editar y gestionar el estado desde el catálogo. Dirección puede consultar. Las dependencias impiden eliminar materias utilizadas. |
| INC-016 | `Maestro.usuario` ya era una relación uno a uno. La interfaz de cuentas solo admitía vincular estudiantes y los accesos docentes comprobaban exclusivamente el rol Maestro. | El mismo servicio valida, confirma y registra el vínculo desde la cuenta o el expediente. Dirección y Pastor Principal ejercen docencia en sus cursos cuando disponen de un expediente activo vinculado. |
| INC-017 | Los expedientes docentes tenían acciones de baja en el ciclo de vida genérico. Faltaban el catálogo operativo, la edición, los estados de acceso y la vinculación. | El catálogo distingue estado del expediente, estado de la cuenta y asignaciones. Dirección recibe avisos sobre cursos activos con docentes inactivos. |
| INC-018 | La asociación visible se originaba en la semilla DEMO de los cursos. `Materia` no tiene una relación con el maestro. El formulario y el servicio de programación exigían una cuenta docente activa. | Una materia puede crearse sin docente ni ciclo. Dirección elige la asignación en cada período, conserva seis materias distintas y puede programar un expediente docente activo sin cuenta. La interfaz indica cuándo falta acceso. |

## Operación y permisos

| Operación | Administración | Dirección | Secretaría | Maestro | Pastor Principal |
|---|---|---|---|---|---|
| Crear, editar y gestionar estados de maestros y materias | Sí | Consulta | — | — | — |
| Crear cuentas y vincular o corregir vínculos docentes | Sí | — | — | — | — |
| Preparar y confirmar programación de seis materias | — | Sí | — | — | — |
| Registrar estudiantes y matrículas | Sí | Sí | Sí | — | — |
| Asistencia, calificaciones y sesiones propias | — | Con vínculo activo | — | Con vínculo activo | Con vínculo activo |
| Auditoría institucional | Sí | Sí | — | — | — |

Los demás permisos siguen las reglas del rol principal. La supervisión institucional de Dirección y del Pastor Principal conserva su alcance previo. Los reportes de docencia habilitados para Pastor Principal se limitan a sus cursos. Dirección puede revisar solicitudes académicas y puede rechazar una solicitud propia, mientras que su aprobación requiere otro operador de Dirección habilitado.

Para vincular, cree una cuenta con rol Maestro, Directora o Pastor Principal. Desde la cuenta o el expediente docente, revise la identidad y confirme la selección. Si hay un vínculo incorrecto, retire el par exacto con un motivo y confirme luego el vínculo correcto. La bitácora registra actor, fecha, expediente y cuenta por identificador. La corrección revoca el acceso a los cursos de inmediato en las siguientes solicitudes. El cambio no elimina cursos ni altera las credenciales.

La materia conserva su identificador y los cursos conservan sus referencias al editar código o nombre. El catálogo muestra el nombre actual y la auditoría conserva los valores anteriores. Los cursos y los borradores de programación protegen las materias y maestros que referencian. La desactivación mantiene las asignaciones existentes y excluye el registro de nuevas programaciones.

## Reportes e impresión

Desde un reporte, seleccione **Vista para imprimir / Guardar PDF**. La presentación utiliza tamaño carta vertical. Las tablas académicas de más de siete columnas pasan a carta horizontal. Los encabezados de tabla se repiten al cambiar de página y los controles de navegación quedan fuera de la impresión. En mecanismos compatibles, el pie numera las páginas. Se conservan las consultas, los cálculos y el alcance de los reportes existentes.

## Datos y compatibilidad

La fase reutiliza la secuencia anual, la reserva, los modelos y las restricciones existentes. No requiere migraciones. En la actualización local desde `c52d5a0`, se comparó la huella de doce tablas académicas, financieras y de auditoría. Se conservan las reglas F10.2C.4, incluidas las seis obligaciones por USD 55.00 y la emisión posterior de graduación.

La DEMO limpia conserva las cinco cuentas administrativas, diez expedientes docentes, 24 materias y tres conceptos financieros. La DEMO completa conserva sus casos académicos y financieros. La nómina privada puede incluir una sección opcional `vinculos_docentes`, un objeto que asigna una cuenta explícita de Dirección o Pastor Principal a un código de la sección `docentes`. Cada código puede aparecer una vez. Con esa declaración el expediente reutiliza la cuenta institucional. La nómina anterior sigue siendo válida y los vínculos también pueden administrarse desde la interfaz. Las pruebas de funciones duales utilizaron un mapeo ficticio.

## Actualización y arranque en Windows 11

Desde PowerShell, cierre con Ctrl+C una instancia anterior y reutilice el repositorio, `.venv` y la nómina privada.

```powershell
Set-Location C:\Proyectos\vidasys-ibv
git status --short
git fetch origin refs/heads/fase-10-demo-institucional:refs/remotes/origin/fase-10-demo-institucional
git switch fase-10-demo-institucional
git merge --ff-only origin/fase-10-demo-institucional
git log -1 --format='%H %s'
$env:F10_NOMINA_ARCHIVO = Join-Path $env:LOCALAPPDATA 'VidaSYS-Demo-Privado\personal.json'
.\.venv\Scripts\python.exe .\iniciar_demo_institucional.py --limpia
```

Abra `http://127.0.0.1:8000/` y use el archivo privado de credenciales que indica la consola. Cada reinicio genera nuevas credenciales. Para usar la DEMO completa, detenga la limpia y ejecute:

```powershell
.\.venv\Scripts\python.exe .\iniciar_demo_institucional.py
```

Agregue `--comprobar` a cualquiera de los dos comandos para validar y salir sin abrir el servidor.

[Recorrido en Chromium y resultados](../evidencias/F102C5/README.md)
