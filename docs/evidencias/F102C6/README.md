# Evidencias de F10.2C.6

## Recorrido en Chromium

El recorrido principal partió de una DEMO limpia. Las fechas se cambiaron desde el panel institucional. Las altas, la foto ficticia, las clases, los cierres de curso, las matrículas y los pagos se completaron desde las interfaces de sus respectivos roles.

| Paso | Evidencia |
|---|---|
| Fecha inicial y franja compartida | [Control temporal](01-control-temporal.png), [avance con el expediente y sus cargos conservados](06-avance-con-datos.png) |
| Identidad y matrícula | [Código permanente](02-expediente.png), [referencia MAT legible](03-matricula.png), [matrícula del siguiente semestre](09-matricula-siguiente.png) |
| Ficha | [Fotografía ficticia y obligaciones](04-ficha.png), [vista de impresión](05-ficha-impresa.png). Chromium generó una página carta vertical de 612 × 792 puntos con ambos espacios de firma. |
| Docencia | [Libro de un estudiante](07-libro-un-estudiante.png), [cierre de curso](08-cierre-curso.png), [programación del último ciclo](10-programacion-ciclo-iv.png), [seis resultados aprobados del ciclo IV](15-resultados-ciclo-iv.png) |
| Historial, graduación y cobros | [Cuatro semestres y 24 inscripciones aprobadas](11-historial-cuatro-semestres.png), [emisión de derechos](12-graduacion.png), [estado de cuenta final](13-cuenta-final.png), [auditoría de cambios de fecha](14-auditoria-temporal.png) |

El recorrido emitió USD 220.00 en cuatro semestres y USD 50.00 en graduación. Se cobraron USD 5.00 de matrícula y USD 50.00 de graduación. El saldo final fue USD 215.00. El cierre de cada curso se hizo mediante la confirmación existente. El sistema carece de un cierre formal de ciclo independiente, por lo que se verificaron los seis resultados de cada ciclo y la matrícula posterior.

## Escala

Los grupos ficticios se prepararon en una instancia de prueba separada del recorrido. Las resoluciones de escritorio fueron 1366 × 768 y 1920 × 1080, y la prueba móvil usó 390 píxeles de ancho.

| Estudiantes | Apertura local observada | Captura |
|---:|---:|---|
| 1 | 636 ms | [Tabla](libro-1.png) |
| 10 | 359 ms | — |
| 20 | 794 ms | — |
| 30 | 900 ms | [Tabla](libro-30.png) |
| 50 | 2179 ms | [Tabla](libro-50.png), [vista individual](libro-individual.png), [vista móvil](libro-movil.png) |

En el grupo de 50 se verificó Tab, búsqueda sin pérdida de cambios, cambio a vista individual y guardado del lote en 1174 ms. Quedó registrada una evaluación de cero y las filas vacías conservaron el estado pendiente. Los tiempos corresponden a una ejecución local.

## Modalidades DEMO

La limpia conservó cinco cuentas administrativas, diez maestros, 24 materias y tres conceptos financieros. La completa pasó 619 comprobaciones y conservó 240 cargos ordinarios de 2027 por USD 2,200.00 brutos y los antecedentes históricos.

## SQLite

Aprobaron las 879 pruebas de la batería completa, con 0 fallos y 0 omisiones. La selección de operación y seguridad aprobó 25 pruebas.

## PostgreSQL

Se usó PostgreSQL 17 local en Docker con TLS verify-full y rol web restringido. La instalación limpia y la actualización desde f8ae4d2 conservaron la huella de seis tablas con estudiantes, matrículas, inscripciones, obligaciones, pagos y detalles. Dos ciclos reservaron números concurrentemente dentro del mismo semestre. La comprobación nativa verificó también el reloj compartido, el retroceso rechazado y la misma decisión de solvencia en el servicio Django y la vista SQL.

Aprobaron 18 pruebas dirigidas de numeración, ficha y solvencia canónica. La batería completa se ejecutó en SQLite. El lanzador nativo por socket requiere binarios del servidor en el host.

[Informe, decisiones y comandos de Windows 11](../../F10.2C.6/README.md)
