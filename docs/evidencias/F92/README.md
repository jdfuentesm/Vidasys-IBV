# F9.1/F9.2 — Validación conjunta

Datos ficticios y SQLite exclusivamente en memoria. Base ecdb9e2, semilla 711,
referencia 2026-11-22. Sin Neon, cambios persistentes o despliegue.

- [Única regresión integral conjunta: 783 pruebas](pruebas_conjuntas.txt): 749 originales,
  18 F9.1 y 16 F9.2. Las pruebas específicas se ejecutaron antes del conjunto.
- [Migración 0005 → 0006 en memoria](migracion_memoria.txt): dos registros históricos
  CANCELACION/MODIFICACION conservados exactamente; nueva acción admitida.
- [Migraciones en seco](migraciones_check.txt): sin cambios pendientes de generar.
- [Integridad inicial F7.1](integridad_inicial.json): huella/conteos/importes conservados,
  619 comprobaciones. No se modifica la semilla ni su generador.
- [Navegador](navegador.json): revisión/confirmación sin JavaScript, GET sin decisión,
  reenvío sin duplicación, Secretaría/Administración solo consulta, sin desbordamiento
  en [390](convenio-390.png), [768](convenio-768.png) y [1366 px](convenio-1366.png).
  Se declara un convenio de una memoria independiente: cambia ACTIVO a INCUMPLIDO,
  conserva USD 40 ya abonados y sus recibos; totales 2764/86/2678 intactos.

La salida PENDIENTE de PostgreSQL que puede aparecer al final de la suite proviene
precisamente del test de guarda que comprueba que no se arranca sin binarios. No es
una prueba nativa aprobada: **paridad y concurrencia PostgreSQL siguen pendientes**.
No se certifica accesibilidad universal ni aceptación con usuarios mediante Chromium.
No hay credenciales, sesiones ni tokens del navegador en las evidencias.

[Implementación y procedimiento](../../financiero/cierre_financiero_F9.md).
