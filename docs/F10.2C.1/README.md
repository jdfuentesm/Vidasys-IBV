# F10.2C.1 · VidaSYS-IBV

Base verificada `c69f53004ca55bdaf1b05c24351c41dd62cf0972`, rama `fase-10-demo-institucional`. Las cuatro correcciones pertenecen al núcleo compartido.

## Operación

| Función | Dirección | Administración | Ambas Secretarías |
|---|---|---|---|
| Consultar calendario y tarifas | Sí | Sí | Sí |
| Configurar calendario | Sí | Sí | No |
| Autorizar nuevas tarifas | Sí | No | No |
| Cobrar con caja propia | No | Sí | Sí |

- INC-003. Dirección abre Configuración financiera → Tarifas institucionales. Registra por separado matrícula y mensualidad a USD 10.00 cada una, elige la fecha de activación aprobada y documenta el motivo. Revisa y confirma ambos registros. Comprueba el historial y el resumen del ciclo. No hay activación automática ni fechas institucionales precargadas.
- INC-004. Configuración financiera → Calendario financiero muestra los ciclos y los pendientes. Seleccionar el período y ciclo, los dos conceptos activos, la emisión común, el vencimiento de matrícula y cinco meses distintos en orden. Cada mensualidad vence el día 10. Revisar y confirmar. Se conserva la cuenta responsable y el instante de la última configuración en los datos del calendario. Se mantiene el bloqueo de reemplazo con matrículas. Desde matrícula se enlaza el calendario y se identifica quién puede configurarlo.
- INC-005. Dirección académica → Programación académica identifica el listado y el detalle como activos. Se retiró el acceso suelto de la plantilla general. Se revisaron los menús por rol y los accesos desde Finanzas, matrícula y escritorio móvil.
- INC-006. Las consultas y los POST de configuración comprueban el rol independientemente de caja. Continúan las identidades individuales y los controles de pagos, anulaciones y beneficios. La revisión firmada de tarifas y calendario caduca en 15 minutos.

## Vigencia y actualización institucional futura

1. Respaldar la base y la configuración de calendario antes de actualizar. Confirmar el destino local o institucional autorizado y probar primero sobre una copia aislada. Con el entorno Django correspondiente configurado, revisar `python manage.py migrate --plan` y aplicar `python manage.py migrate`. No utilizar el instalador de bases vacías en una actualización.
2. La migración aditiva `financiero/0007_tarifas` crea Tarifa y TarifaAplicada con relaciones protegidas. No recorre ni cambia obligaciones. Las anteriores a la migración quedan sin vínculo inferido. La fecha es única por concepto y el importe decimal debe ser positivo, conforme a la validación preexistente de Obligacion. Se impiden cambios y borrados de versiones por la aplicación. Restringir el acceso SQL directo a la base.
3. Activar ambos conceptos por la interfaz como se indica arriba. La fecha puede ser hoy o futura. Para cada emisión se toma la versión más reciente con vigencia menor o igual a la fecha del calendario. Las seis obligaciones comparten emisión. Una versión futura puede afectar emisiones futuras aunque el registro de matrícula se haga antes. Nunca se revalorizan obligaciones ya creadas.
4. Sin cobertura para esa fecha se revierte el alta completa. Revisar el calendario con Dirección. Si se necesita una emisión anterior a la primera vigencia, se requiere una decisión institucional específica. No retrofechar para sortear el bloqueo.
5. Verificar expedientes previos, saldos y recibos antes de habilitar operaciones. La DEMO completa y las pruebas de regresión que reproducen pagos anteriores mantienen USD 20 mediante versiones sintéticas explícitas. Los indicadores de esa simulación se mantienen separados del nuevo total ordinario de USD 60.

## Windows 11 · PowerShell desde el repositorio

Requiere Git, Python 3.12 y la nómina privada autorizada fuera del repositorio. Verificar que no haya cambios pendientes ni divergencias antes de actualizar.

```powershell
git status --short --branch
git switch fase-10-demo-institucional
git pull --ff-only origin fase-10-demo-institucional
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:F10_NOMINA_ARCHIVO = (Resolve-Path (Read-Host "Ruta del JSON privado de capacitación")).Path
.\.venv\Scripts\python.exe iniciar_demo_institucional.py --limpia
```

Abrir http://127.0.0.1:8000/ y consultar el archivo temporal privado indicado en consola. Detener con Ctrl+C. La base en memoria se pierde al salir. Para la DEMO completa ejecutar en la misma consola `.\.venv\Scripts\python.exe iniciar_demo_institucional.py`. El lanzador aplica las migraciones en memoria. No requiere configurar PostgreSQL ni servicios externos.

## Evidencias del 13 de diciembre de 2026

Se inició `python iniciar_demo_institucional.py --limpia` con nómina ficticia externa. Chromium automatizado usó formularios y enlaces desde la raíz, sin Admin, SQL ni rutas internas introducidas manualmente. Las capturas ocultan identificadores de acceso en las zonas marcadas. Se corrigió un error de plantilla al abrir el calendario y se retomó desde esa página. Las etiquetas de período y revisión se precisaron después del recorrido.

1. Dirección confirmó [dos períodos](periodos.png) con seis asignaciones cada uno, [ciclo I](plan1.png) y [ciclo II](plan2.png). [Menú móvil](movil.png).
2. [Tarifas](tarifas.png) vigentes desde el 01/01/2027 exclusivamente para el ensayo y [calendarios](calendarios.png).
3. Registro de una alumna ficticia, [matrícula](matricula.png) y [seis obligaciones por USD 60](cuenta-inicial.png).
4. Secretaría abrió [caja](caja.png), registró [USD 10](pago.png), emitió y volvió a consultar el [recibo](recibo.png). [Saldo de USD 50 y solvencia vigente](cuenta-final.png) antes de los vencimientos.

| Comprobación | Resultado |
|---|---|
| SQLite en memoria, academico.test_settings | 601 pruebas correctas de financiero, academico, core.test_navegacion, core.test_operativa y core.test_integracion_f86 |
| demo_institucional.settings_local | 7 pruebas correctas. DEMO completa con --comprobar, 40 matrículas, 240 obligaciones y 132 pagos en el escenario 2027 |
| PostgreSQL 17.12 local aislado | Instalación vacía, actualización desde la base del commit previo y 4 pruebas de financiero.test_tarifas correctas |
| Actualización con historial | Una matrícula, seis inscripciones, seis obligaciones de USD 20 y un pago parcial de USD 5. SHA-256 idéntico antes y después sobre filas ORM ordenadas de matrícula, inscripción, obligación, pago y detalle, 49c4b690aebc7d9acf31d9857a40fdd8572fe493e8c79d52a79793e60b946271 |
| Vigencia controlada en ambos motores | Emisión 01/01/2027 a USD 10, pago de USD 10. Desde 01/01/2028, USD 15 y cinco de USD 12 exclusivamente de prueba. Saldo acumulado USD 125. Recibo y pendientes anteriores idénticos. Solvencia cambia al vencer la primera mensualidad impaga |
| Concurrencia PostgreSQL | Dos conexiones compitieron por la misma fecha y concepto. Una única versión aceptada. Dos altas simultáneas idénticas dejaron una matrícula con seis obligaciones y cinco mensualidades uniformes |

El ensayo PostgreSQL se realizó por separado con binarios locales y socket privado. La batería SQLite tiene un comprobador auxiliar que indica que no detecta binarios en PATH. No se ejecutó toda la batería en PostgreSQL ni se probó Windows de forma nativa. No se usaron Neon, Render ni datos reales. No se incluyeron INC-001, INC-002 ni publicación web.
