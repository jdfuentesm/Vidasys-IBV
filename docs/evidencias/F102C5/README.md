# Evidencias de F10.2C.5

Recorrido real en Chromium desde una DEMO limpia. Se usaron expedientes y cuentas ficticias y se fijó el reloj de la DEMO al 4 de enero de 2027 para preparar el semestre y registrar una clase en la fecha del ensayo. Las capturas proceden de las interfaces institucionales.

| Bloque | Capturas y comprobaciones |
|---|---|
| Administración | [Expediente docente nuevo](01-maestro.png), [Vinculación confirmada](02-vinculo.png), [Materia creada](03-materia-creada.png), [Materia editada](03-materia-editada.png) |
| Dirección | [Programación confirmada de seis materias](04-programacion.png), [Calendario de seis obligaciones por USD 55.00](05-calendario.png) |
| Secretaría | [IBV-2027-0001](06-codigo.png), [IBV-2027-0002](07-codigo.png), [Matrícula con referencia semestral automática](08-matricula.png), [Recibo de USD 5.00](09-recibo.png) |
| Docencia | [Curso propio tras cambiar la contraseña temporal](10-curso-propio.png), [Asistencia de los dos estudiantes](11-asistencia.png), [Calificaciones provisionales](12-calificaciones.png). Los intentos de abrir el calendario y el libro de otro curso devolvieron HTTP 404. |
| Reportes y auditoría | [Reporte académico imprimible](13-reporte-academico.png), [Reporte financiero imprimible](14-reporte-financiero.png), [Auditoría](15-auditoria.png), [Centro de configuración en móvil](16-movil.png) |

La exportación local de Chromium obtuvo una página académica carta horizontal de 792 × 612 puntos y dos páginas financieras carta vertical de 612 × 792 puntos, con numeración de páginas. Los nombres, importes y estados provienen del mismo recorrido de prueba.

## Verificación técnica

- Batería completa SQLite. Aprobaron las 875 pruebas ejecutadas, con 0 fallos y 0 omisiones. La selección final de regresión de administración, supervisión y reportes aprobó 33 pruebas.

- PostgreSQL 17.12. Aprobaron las 23 pruebas dirigidas de administración académica y solvencia, con 0 fallos.
- PostgreSQL 17.12 local con TLS `verify-full` y rol web restringido. Se comprobaron la instalación limpia, dos altas paralelas con la misma reserva, dos altas paralelas con reservas distintas y dos vinculaciones simultáneas para una cuenta. Cada reserva produjo un expediente. Las tres altas recibieron códigos consecutivos y la carrera de vínculos produjo un vínculo y un evento.
- Actualización local desde `c52d5a0`. No quedaron migraciones pendientes y coincidió la huella de doce tablas con estudiantes, materias, maestros, asignaciones, matrículas, inscripciones, tarifas, calendario, cargos, recibo, detalle y auditoría.
- La DEMO limpia abrió con cinco cuentas administrativas, diez maestros, 24 materias y tres conceptos financieros. La DEMO completa pasó 619 comprobaciones de conciliación, emitió 240 cargos brutos por USD 2,200.00 en 2027 y conservó los escenarios históricos. En la DEMO completa con vínculos ficticios declarados se verificó el acceso propio de Dirección, Pastor Principal y un maestro ordinario.
- Se usó PostgreSQL desechable en Docker para las pruebas nativas dirigidas. La suite completa del proyecto se ejecutó con SQLite. El lanzador que crea un clúster por socket requiere binarios PostgreSQL en el host.

[Informe y comandos Windows 11](../../F10.2C.5/README.md)
