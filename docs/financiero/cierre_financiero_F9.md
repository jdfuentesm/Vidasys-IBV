# F9.1/F9.2 — Cierre financiero (2026-11-30)

Base: `ecdb9e294e070eab0acd4d4ea9e70f9d5d5e1328`, rama
`semana-9-rutas-calificaciones`. Interfaces F8 congeladas; únicamente se incorpora el flujo funcional autorizado F9.2.
Commit local conjunto tras validación; sin push/despliegue, Neon o cambios persistentes.

## F9.1 implementada; validación nativa pendiente

Se corrigió la discrepancia verificable: SQL no consideraba padrinazgos y Django
agregaba una excepción F6. `database/scripts/25_solvencia_canonica_f91.sql` incorpora
la cobertura efectiva en la función existente, sin modificar su firma ni tablas.
Django y las lecturas por lote usan ese resultado; se eliminó el OR paralelo en Python.
El saldo financiero y la clasificación informativa no se convierten en otra fórmula de acceso.

| Consumidor | Decisión vigente |
| --- | --- |
| `consultas.solvente` / `solvente_sql` | Misma función SQL 25, fecha institucional explícita |
| `lectura.EstadoFinanciero` → F7, paneles y `aportes.detalle_solvencia` | Invocación SQL por lote; sin excepción booleana Python |
| Portal académico / expediente / convenios | Servicio canónico; acceso se revalida en el servidor |
| Vistas SQL 16/17 y resumen 14 | Conservan contratos; invocan directa/indirectamente la misma función |
| SQL 15 | Antecedente histórico, no versión vigente para F9.1 |
| SQLite de pruebas/simulación | Extrae literalmente las tres condiciones del SQL 25; no es prueba de ejecución PL/pgSQL |

Reglas conservadas: deuda vencida con saldo a cargo bloquea, no vence el mismo día;
solo pagos REGISTRADO y donaciones RECIBIDA reducen saldo. Beca se refleja en monto neto.
Convenios ACTIVO/CUMPLIDO cubren las obligaciones incluidas; una cuota ACTIVO vencida
con pendiente o un INCUMPLIDO formal bloquean. Cobertura autorizada, activa e iniciada
protege el pendiente, limitado al saldo: una reserva futura no protege, vencer la fecha
límite no la elimina y una anulación restaura el pendiente del compromiso. No se crean
pagos, descuentos, créditos o cancelaciones automáticas de beneficios.

Pruebas: 749 originales conservadas + 16 casos de contrato y 2 guardas del ejecutor.
Cubren Django/SQL/cuenta/reportes/portal y, en motor PostgreSQL, las tres vistas SQL.
Los cambios directos de fechas/estados en tests representan fixtures históricos, no
servicios autorizados para alterar convenios o beneficios reales.

## SQL versionado y puesta en servicio futura

F9.1 no agrega migración Django ni DDL sobre tablas `managed=False`.
F9.2 prepara `financiero/0006_declaracion_incumplimiento`, exclusivamente sobre
`revision_convenio`: incorpora la acción INCUMPLIMIENTO y amplía su CHECK de destino.
Las migraciones 0001–0005 permanecen intactas. Se verificó 0005 → 0006 en memoria
conservando filas históricas de cancelación/modificación. No se aplicó en PostgreSQL. La actualización
SQL 25 es explícita: CREATE OR REPLACE de la función existente, con misma firma, sin
DROP de vistas, DML de datos, concesiones nuevas o cambio de propietario. El constructor
de **base vacía** incorpora 25; conserva íntegramente sus comprobaciones de destino.
No usarlo en una base existente. No se modificó el bloqueo de migraciones de la demo.

Antes de aplicar posteriormente, en destino aislado y con autorización:

1. Verificar tablas F6 y columnas exactas, permisos SELECT del rol invocador, propietario
   de la función, zona America/El_Salvador y dependencias/vistas existentes.
2. Guardar definición previa mediante `pg_get_functiondef`, privilegios y respaldo
   verificado. Probar primero en copia sintética, no en Neon.
3. Aplicar SQL 25 dentro de una transacción y ejecutar el contrato de paridad; confirmar
   únicamente con resultados esperados, conteos/importes intactos y vistas compatibles.
4. Actualizar código F9.1 **después** de la función; no arrancarlo con SQL 15: perdería
   la cobertura F6 y restringiría indebidamente el acceso. No activar un despliegue ahora.
5. Ante error, revertir la transacción; si ya se confirmó, restaurar definición/versión
   de aplicación coordinadas desde el respaldo. No recrear tablas ni borrar historia.

En el cierre inicial F9.1 faltaban binarios. F9.3/F9.4 posteriormente habilitó PostgreSQL
17.12 y verificó paridad, migraciones y concurrencia representativas en bases sintéticas.
Ver [resultado vigente](../despliegue/F93_F94_integracion_postgresql.md).
Está preparado `herramientas/probar_solvencia_pg.py`: crea únicamente un clúster nuevo
bajo carpeta temporal privada, escucha solo por socket Unix y descarta datos al terminar.
No acepta DSN/host de producción, no lee `.env`, elimina variables PG/DB heredadas y
rechaza un worker sin autorización del propio lanzador. No instala PostgreSQL.

```bash
python -B herramientas/probar_solvencia_pg.py --postgres-bin /ruta/postgresql/bin
```

Ejecutar en Linux/WSL, sin root, con binarios ya disponibles. Sin binarios devuelve 2 y
PENDIENTE, nunca un éxito ficticio ni sustitución por SQLite. El ensayo arma un esquema
sintético vacío: no certifica esquema histórico, restricciones externas o concurrencia.

## F9.2 implementada — decisión institucional confirmada

Solo Dirección activa declara **manualmente** ACTIVO → INCUMPLIDO, con motivo y al menos
una cuota vencida con saldo pendiente. El mismo día no es vencimiento superado. No hay
gracia ni automatismo. Secretaría y Administración consultan, sin facultad de declaración.

Ruta: detalle del convenio → «Revisar declaración de incumplimiento» → motivo/revisión
de cuotas → confirmación. GET no escribe, POST exige CSRF. La vista y el servicio validan
el rol; el servicio lo vuelve a leer bloqueado. Sin JS funciona el mismo formulario.
No se rediseñan otras interfaces, contratos o permisos.

El servicio usa actor → estudiante → obligaciones → convenio → cuotas, compatible con
cobros y revisiones. Firma de estado, cuotas/saldos e importes/descuentos: si cambian,
rechaza la confirmación. Estado y fecha de actualización del convenio más historial se
guardan en una sola transacción. Un fallo revierte ambos. La clave UUID única recupera
el resultado original sin ejecutar otra transición; UUID con otro actor/motivo/destino
se rechaza. Un reenvío después del cumplimiento total conserva CUMPLIDO.

La auditoría inmutable contiene responsable, fecha, motivo, fotografías anteriores y
aplicadas, cuotas vencidas y transición. Se consulta en el detalle original y en F7.
No cambia pagos, recibos, obligaciones, cuotas, becas o coberturas. Se permiten convenios
con abonos previos; se conserva la política vigente: abono parcial mantiene INCUMPLIDO,
pago total de cuotas lleva a CUMPLIDO. La solvencia canónica refleja ese estado sin crear
otra deuda, intereses, penalizaciones o cancelar beneficios.

Pruebas específicas F9.2: permisos por rol/inactividad/cambio de rol, motivo/UUID/firma,
cuotas pagadas/anuladas/no vencidas, datos obsoletos por abono o cambio de fecha, reenvíos,
conservación de pagos y becas, rollback, historial/constraint, HTTP/CSRF y consultas.
La validación representativa de bloqueos y concurrencia reales se ejecutó después
en F9.3/F9.4; su alcance sintético está documentado en el informe de integración.

## Validación conjunta y siguiente paso

Una regresión integral conjunta, después de las pruebas dirigidas: **783 pruebas**
(749 originales + 18 F9.1 + 16 F9.2). Check de Django, migraciones en seco y diff check.
F7.1 conserva semilla, conteos, huella e importes; la prueba de navegador F9.2 modifica
solo un convenio de un servidor independiente en memoria, sin alterar el generador.
[Evidencias F9.2 y cierre conjunto](../evidencias/F92/README.md).

No hay bloqueo institucional pendiente para F9.2. F9.3/F9.4 verificó después paridad y concurrencia representativas en PostgreSQL
sintético. Antes del despliegue siguen pendientes el DDL real de destino, seguridad y
configuración productiva, recuperación y aceptación con usuarios.
La reversión de 0006 no es segura si ya hay historial INCUMPLIMIENTO: conservarlo y
preparar una corrección hacia adelante; no eliminar auditoría para volver al CHECK antiguo.
