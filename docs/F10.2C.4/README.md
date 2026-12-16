# F10.2C.4 — Preparación semestral y derechos de graduación

## Operación

1. En **Configuración institucional**, Dirección crea o abre el período, indica las fechas académicas y confirma las seis materias, docentes y horarios de cada ciclo.
2. En **Calendario financiero**, seleccione el año, el semestre y el ciclo. Puede aplicar la misma configuración a otros ciclos del mismo año y con las mismas fechas académicas. La vista previa identifica los ciclos y presenta las fechas, los importes y las vigencias. Si falta una tarifa ordinaria, la vista previa ofrece a Dirección un enlace con el concepto, importe inicial sugerido y vigencia editable.
3. Revise las seis obligaciones y confirme. Si un ciclo ya tiene matrículas, el sistema conserva su calendario y rechaza el lote completo. La programación académica y el calendario financiero se guardan por separado. Los perfiles que almacenan calendarios en archivos guardan un ciclo por operación.
4. Secretaría puede registrar y matricular sin pago previo. Para cobrar utilice la caja y el flujo de recibos habitual. El sistema registra la fecha efectiva del pago y conserva el vencimiento original. La fecha de contabilización y la solvencia siguen las reglas existentes.

| Cargo | Vencimiento | Tarifa inicial |
|---|---|---:|
| Matrícula | Primer día de clases | USD 5.00 |
| Cinco mensualidades | Día 15 de enero a mayo o de agosto a diciembre | USD 10.00 cada una |
| Total ordinario | Seis obligaciones por semestre | **USD 55.00** |
| Derechos de graduación | Fecha de emisión después de finalizar el ciclo IV | USD 50.00 |

Dirección puede cambiar el día mensual entre el 1 y el 28 mientras el calendario siga sin operaciones. La fecha de emisión se toma del inicio de clases. La opción avanzada de Dirección permite anticipar la emisión desde hoy hasta el inicio de clases, con tarifa aplicable en esa fecha y siempre que respete los vencimientos. El fin académico no limita los vencimientos mensuales. Las tarifas se resuelven por vigencia en la fecha de emisión y cada obligación queda vinculada a la versión que la originó.

Los semestres I, II y III suman USD 55.00 cada uno. El IV suma USD 105.00 después de emitir graduación. Los totales de referencia son USD 110.00 en el primer año, USD 160.00 en el segundo y USD 270.00 para la carrera, antes de beneficios.

## Graduación

Desde el estado de cuenta, Dirección abre **Preparar derechos de graduación**, elige la matrícula de cierre de ciclo IV, revisa el importe vigente y confirma. El sistema exige que el ciclo haya terminado, que sus seis cursos estén finalizados, que los resultados de la matrícula estén aprobados y cerrados y que consten las seis materias aprobadas. En la repetición de cuarto ciclo puede reconocer materias ya aprobadas en otros ciclos IV. El calendario presenta el importe como futuro y el estado de cuenta lo incorpora al confirmarse la emisión.

Se usa el expediente como identidad de la única trayectoria que representa el modelo académico actual. La relación única y el bloqueo del expediente impiden duplicados al confirmar en paralelo o elegir otra matrícula de ciclo IV. Cada emisión crea una obligación independiente, registra la versión de tarifa y deja un evento de auditoría. El cargo aparece por separado en el estado de cuenta, recibo y reportes de cobros. Secretaría o Administración lo cobran en su propia caja.

Traslados, trayectorias independientes dentro de un mismo expediente, exenciones, graduación con resultados reprobados o inconclusos y emisión del título quedan pendientes de una política institucional. Se conserva el alcance vigente de becas, convenios y padrinazgos para matrícula y mensualidades.

| Operación | Dirección | Administración | Secretaría |
|---|---|---|---|
| Preparar y confirmar programación | Sí | Consulta | Consulta |
| Configurar calendario | Sí | Sí | Consulta |
| Autorizar tarifas, cambiar día mensual y usar emisión avanzada | Sí | Consulta de tarifas | Consulta de tarifas |
| Emitir derechos de graduación | Sí | Consulta del cargo | Consulta del cargo |
| Cobrar y emitir recibos | Consulta | Sí | Sí |
| Consultar auditoría institucional | Sí | Sí | Según permisos vigentes |

## Migración y continuidad

La migración `financiero.0009_derechograduacion_and_more` admite la referencia `GRADUACION` y crea `financiero_derechograduacion` con unicidad por expediente y obligación. La instalación nueva aplica las migraciones gestionadas. En una actualización autorizada, el propietario DDL aplica la migración antes de revisar y conceder privilegios para las tablas nuevas. El rol web necesita lectura e inserción del registro de graduación y uso de su secuencia. El archivo de privilegios revoca actualización, borrado y truncado de ese registro.

Los calendarios v1 y v2 se conservan para consulta, al igual que las obligaciones, sus tarifas aplicadas, fechas, recibos, resultados, beneficios y auditoría. El calendario v3 se guarda por confirmación explícita. Para seguir inscribiendo con la estructura nueva cuando el calendario anterior ya tenga operaciones, prepare un ciclo nuevo mediante la interfaz y conserve las matrículas existentes. Las pruebas nativas verificaron la migración sobre datos de `bb0e654` y compararon una huella de los registros antes y después. La restauración se probó en una base local separada.

## DEMO en Windows 11

En PowerShell, cierre con Ctrl+C cualquier instancia previa. Desde el repositorio y entorno virtual existentes:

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

Abra `http://127.0.0.1:8000/`. La consola indica la ubicación del archivo privado de credenciales de esa sesión. Abra ese archivo localmente y use la cuenta correspondiente. Cada reinicio genera credenciales nuevas. Para la DEMO completa, cierre la limpia y ejecute:

```powershell
.\.venv\Scripts\python.exe .\iniciar_demo_institucional.py
```

Ambas modalidades funcionan en SQLite en memoria. Agregue `--comprobar` para validar y salir sin abrir servidor. La DEMO limpia incluye cinco cuentas administrativas, diez docentes con sus cuentas, 24 materias y los tres conceptos financieros sin vigencias inventadas. La completa emite 240 obligaciones ordinarias para 40 matrículas de 2027 por USD 2,200.00 brutos y conserva 40 matrículas históricas con 240 obligaciones por USD 4,800.00 brutos. En el escenario de 2027 el cuarto ciclo sigue en curso en la fecha de referencia, por lo que graduación tiene cero cargos.

[Capturas y resultados de verificación](../evidencias/F102C4/README.md)
