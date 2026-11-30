# Pastor Principal — Supervisión institucional

Desde Inicio o `/supervision/`, exclusivamente con cuenta activa PASTOR_PRINCIPAL.
Consulta agregada de solo lectura, sin expedientes, identificadores de estudiantes,
identidades/contactos de donantes, responsables de operaciones, recibos o motivos privados.
No se habilitan los reportes detallados de otros roles ni ninguna operación de escritura.

- Académico: activos, matrículas vigentes, docentes, cursos y resultados registrados de
  cursos finalizados. Se cuentan inscripciones, no personas; notas activas no son definitivas.
- Período: efectivo recibido/desembolsado, resultado y asistencias realmente registradas.
- Situación actual: saldo financiero, cargo estudiantil, cobertura efectiva, compromisos
  pendientes y reservas de inicio futuro; solvencia canónica de todo el expediente.
- Apoyos/convenios: becas aplicadas, padrinazgos autorizados históricos, ACTIVO e INCUMPLIDO.

Fechas filtran efectivo/asistencia, no reconstruyen saldos o resultados históricos. El
ciclo selecciona el alcance; solvencia considera también otras deudas de esos estudiantes.
Sin filtros, el período es el mes actual. Fechas vacías permiten todo el registro.
Con ciclo, ingresos/gastos generales no se reparten arbitrariamente entre cohortes.
Becas no son egresos, coberturas/compromisos no son ingresos y cuotas no duplican deuda.

CSV e impresión usan exactamente la misma selección agregada. Solo se aceptan desde,
hasta, ciclo y formato; identificadores personales, filtros repetidos o JSON se rechazan.
GET/HEAD únicamente, protección CSRF intacta, respuestas privadas sin caché. Un fallo de
lectura devuelve 503 sin cifras parciales. El perfil no adquiere permisos de administración.

Fuentes: consultas académicas existentes y F7/EstadoFinanciero/F9.1. Solo se añade a la
lectura una suma de reservas futuras ya calculadas; no cambia fórmula, estado o regla.
No hay modelos, migraciones ni dependencias nuevas.

Validación: 20 casos específicos; [regresión integral y navegador](../evidencias/PASTOR/).
La prueba histórica que esperaba un inicio vacío se actualiza a la capacidad autorizada,
conservando sus verificaciones de menú y prohibición de operaciones.

Recorrido: iniciar con `sim-pastor-principal` en el ensayo temporal F7.1; revisar Inicio,
filtrar ciclo/período, borrar fechas para el acumulado, descargar CSV e imprimir. Repetir
con teclado, sin JS y en teléfono. Rutas de finanzas, usuarios, caja, decisiones y notas
siguen denegadas. Credencial aleatoria solo en la consola del lanzador, nunca en Git.

Semilla 711 y referencia 2026-11-22: conteos/huella originales y 2764/86/2678/1952
conservados. El navegador usa el reloj real: al 30 de noviembre una reserva de 120 ya
inició, por lo que cobertura 760/cargo 1192 y 32 solventes no contradicen los 640/1312 y
31 solventes del día de referencia. Se cotejó con F7 al mismo reloj, sin cambiar fechas.

F9.1/F9.2 publicado en `cd479d54545bb6ee17a6de1c6f3d38d2b36917ec` antes de este módulo.
Este módulo requiere autorización separada para push. Paridad/restricciones/concurrencia representativas PostgreSQL se comprobaron después
en [F9.3/F9.4](../despliegue/F93_F94_integracion_postgresql.md). DDL real de destino,
seguridad productiva, despliegue y aceptación real siguen pendientes. No hay
certificación de accesibilidad universal por las pruebas Chromium/teclado.
