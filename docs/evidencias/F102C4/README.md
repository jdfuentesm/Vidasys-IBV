# Evidencias de F10.2C.4

Capturas reales obtenidas en Chromium contra procesos locales con datos ficticios. Las pantallas de enero y agosto corresponden a la DEMO limpia, utilizando los perfiles institucionales. El ensayo visual de graduación parte de un expediente ficticio con el ciclo IV ya cerrado y aprobado. La revisión y la emisión del cargo se realizaron desde la interfaz de Dirección.

| Recorrido | Capturas |
|---|---|
| Configurar el período, las seis materias y las vigencias | [Centro](01-centro.png), [Programación](02-programacion.png), [Tarifas](03-tarifas.png) |
| Revisar los cinco meses y el total ordinario de USD 55.00 | [Enero a mayo](04-calendario-vista-previa.png), [Agosto a diciembre](15-calendario-agosto.png), [Período preparado](05-preparacion.png) |
| Registrar, matricular y cobrar | [Expediente](07-expediente.png), [Matrícula sin pago inicial](08-matricula.png), [Estado de cuenta](09-estado-de-cuenta.png), [Recibo de USD 5.00](13-recibo.png), [Saldo de USD 50.00](14-saldo.png) |
| Consultar desde escritorio y móvil | [Auditoría](11-auditoria.png), [Reportes](16-reportes.png), [Centro en móvil](12-movil.png) |
| Autorizar y comprobar el cargo separado | [Vista previa de USD 50.00](17-graduacion-vista-previa.png), [Total de USD 105.00](18-graduacion-saldo-105.png) |

## Verificación

- Batería completa SQLite. Se ejecutaron 868 pruebas y aprobaron las 868, con 0 fallos y 0 omisiones. La selección financiera y de configuración ejecutada por separado aprobó 37 pruebas.

- SQLite en memoria. La DEMO limpia abrió con cinco cuentas administrativas, diez docentes, 24 materias y tres conceptos. La DEMO completa pasó 619 comprobaciones de conciliación y generó 240 cargos ordinarios por USD 2,200.00 brutos, con graduación en cero. Se verificó también un pago posterior al vencimiento, con fecha real, saldo de USD 50.00 y vencimiento original conservado.
- PostgreSQL 17.12 local. Instalación limpia con TLS `verify-full`, 16 pruebas de solvencia canónica aprobadas, 0 fallos. El flujo integrado comprobó matrícula, cobro idempotente, asistencia, notas, solvencia, vistas y permisos. El escenario mínimo emitió seis obligaciones por USD 55.00. El rol web restringido realizó dos intentos concurrentes y produjo un solo derecho de graduación, un solo evento de auditoría y un cobro separado de USD 50.00. El rol web recibió denegación al intentar borrar el registro de graduación.
- PostgreSQL 17.12 local. La actualización desde `bb0e654` conservó la huella de matrícula, inscripciones, obligaciones, tarifas, calendario, pago, detalle y auditoría. La restauración en otra base recuperó las siete obligaciones históricas. La DEMO completa coincidió con SQLite en los 11 indicadores del resumen de paridad.
- Cobertura PostgreSQL dirigida. El lanzador del repositorio que crea su propio clúster por socket requiere binarios nativos en el host. Los ensayos anteriores usaron un PostgreSQL 17.12 desechable en Docker. La batería completa de Django corresponde a SQLite.

[Informe y comandos de Windows 11](../../F10.2C.4/README.md)
