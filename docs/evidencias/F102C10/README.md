# Evidencias F10.2C.10

Los ensayos se ejecutaron con estudiantes ficticios y conexiones locales.

## Reproducción

| Operación sobre el commit base | Resultado |
|---|---|
| Tres envíos al mismo identificador de ciclo | Una matrícula y seis inscripciones. Los otros envíos recuperaron el registro existente. |
| Dos ofertas de ciclos II y IV en el mismo semestre, en ambos órdenes | Dos matrículas. En el caso II→IV se generaron doce obligaciones por USD 110. |
| Tres ofertas con identificadores distintos del mismo ciclo formativo II | Tres matrículas y dieciocho obligaciones por USD 165. |

La última prueba reconstruye una vía compatible con el hallazgo del propietario. Su base de datos de Windows no se inspeccionó en este ensayo.

## Resultados técnicos

- Batería completa SQLite. 894 pruebas aprobadas.
- PostgreSQL 17.12 con rol web restringido. 7 pruebas dirigidas aprobadas. Dos cuentas concurrentes confirmaron una sola matrícula en ofertas equivalentes. Una segunda validación con revisión obsoleta se rechazó.
- Instalación limpia, actualización y restauración local PostgreSQL aprobadas. La comparación de la matrícula histórica, obligaciones, pago, aplicación y recibo coincidió antes y después.
- Diagnóstico previo de un destino con dos matrículas activas en el mismo semestre. Se notificó el grupo afectado y se detuvo la migración con ambas filas intactas.
- Recorrido de la DEMO. 119 antecedentes autorizados en una operación, 10 matrículas, 60 inscripciones, 60 cargos ordinarios por USD 550, dos saldos anteriores por USD 50, total USD 600 e ingresos de caja USD 0.
- Chromium. Administración importó y recibió 403 al intentar autorizar. Dirección revisó una selección de 118 tras excluir una fila, confirmó después las 119 y otorgó la continuidad del caso incompleto. Secretaría verificó una sola matrícula tras el doble clic y la exclusión del expediente en la selección del mismo semestre. Un estudiante consultó su trayectoria desde una cuenta vinculada manualmente.

## Capturas

| Captura | Resolución |
|---|---|
| [Revisión del lote con una materia sin respaldo](01-revision-lote-1366.png) | 1366 × 768 |
| [Confirmación explícita de 119 antecedentes](02-confirmacion-1366.png) | 1366 × 768 |
| [Historial incompleto que requiere autorización](03-historial-incompleto-390.png) | 390 × 844 |
| [Oferta habilitada después de la autorización](04-matricula-oferta-390.png) | 390 × 844 |
| [Matrícula registrada y acceso a la ficha](05-matricula-existente-390.png) | 390 × 844 |
| [Trayectoria institucional del expediente](06-trayectoria-expediente-1366.png) | 1366 × 768 |
| [Vista previa tras excluir un antecedente](07-exclusion-1366.png) | 1366 × 768 |
| [Trayectoria en el portal del estudiante](08-portal-estudiante-390.png) | 390 × 844 |

Escala de Chromium al 100 %. Las capturas se tomaron en el viewport completo. La aceptación manual por el Instituto queda pendiente.
