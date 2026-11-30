# F9.3/F9.4 — Evidencia nativa, separada de SQLite

- [PostgreSQL: 607 pruebas aprobadas](pruebas_postgresql.txt), sin errores/omisiones
  dentro de la selección compatible. Tres pruebas que exigen SQLite se excluyen solo
  de esta selección y se conservan completas en la regresión SQLite.
- [SQLite: 805 pruebas aprobadas](pruebas_sqlite.txt), única ejecución integral final.
- [Resultado PostgreSQL](resultado_postgresql.json): instalación nueva (27 migraciones),
  actualización desde 0005 (26 → 27), 48 modelos comparados y datos históricos intactos,
  SQL 25/26, 12 carreras con PID distintos y espera Lock verificada en servidor.
- El mismo JSON conserva F7.1: 40 estudiantes, 240 obligaciones, 132 pagos, 619 controles
  conciliados, resultados académicos e importes originales; once mediciones de pantallas.

La salida «PENDIENTE: faltan binarios» que aparece en los logs pertenece a la prueba
negativa que simula esa ausencia. El servidor real usado fue PostgreSQL 17.12 y se
cerró al terminar. El runner ejecutó con un rol sin superusuario ni creación de bases.
Los 403/404 esperados de pruebas de permisos no son fallos.

Solo datos sintéticos. Sin bases, contraseñas, sesiones, tokens o logs de servidor
incluidos. No se certifica el esquema histórico no versionado de un destino externo,
TLS/seguridad productiva, carga arbitraria o recuperación ante caída eléctrica.
[Alcance y reproducción](../../despliegue/F93_F94_integracion_postgresql.md).
