# F9.5 — Evidencias sintéticas

- `pruebas_seguridad.txt`: pruebas dirigidas de configuración, CSRF, métodos HTTP,
  política/alta inicial, rollback de auditoría, limitador por IP/identificador,
  concurrencia entre hilos y contador compartido con otro proceso, logs y health.
- `servidor_web.txt`: Gunicorn23 real en 127.0.0.1, perfil productivo, build/collectstatic,
  WhiteNoise con manifiesto, proxy HTTPS simulado sobre loopback, cookies Secure/HttpOnly,
  headers, redirect301, CSRF403, health503 y ausencia de query/secretos en logs.
  **No equivale a probar el certificado público, proxy Render o TLS remoto de Neon.**
- `recuperacion_postgresql.json`: PostgreSQL17.12 real con sockets privados; instalación
  nueva por el código F9.5 y 27 migraciones reales; segunda instalación rechazada;
  ACL mínimas de `deploy/privilegios_web.sql` ejercitadas con F7.1 completo;
  custom dump/restore en destino nuevo, datos de 57 tablas y 55 secuencias conservados,
  catálogo/constraints verificados mediante parser PG, rollback DDL y origen conservado.
  `tls:false` es correcto para el socket privado de este ensayo. Producción remota
  requiere verify-full. El bloqueo por 50 cuentas simuladas es una **prueba positiva**
  de prevención; no un error de la restauración ni una base productiva utilizada.
- `regresion_sqlite.txt`: regresión integral final y resultado real, sin PostgreSQL.

El primer recorrido integral señaló cinco aserciones de presentación que asumían
ausencia global de formularios o un único CSRF en toda la página. Se ajustaron al
contenido operativo (`main`) para permitir únicamente el formulario independiente
de logout del encabezado, manteniendo las verificaciones de solo lectura, permisos,
campos y tokens operativos. Los 75 casos de esos cuatro módulos pasaron después
del ajuste; se volvió a ejecutar la regresión integral final. No se eliminaron pruebas.

F7.1 conserva 40 estudiantes, 240 obligaciones, 132 pagos y 619 comprobaciones
CONCILIADO. Ingresos2764 / egresos86 / resultado2678 / saldo1952. No se repiten las
607 pruebas nativas ni las 12 carreras F9.4: sus componentes académicos/financieros
permanecen intactos. El ensayo de recuperación no se presenta como otra suite de607.

`check --deploy` tiene tres excepciones específicas documentadas (W005, W021, mail.E001),
por subdominios/preload y correo deshabilitado. No se ocultan otras advertencias.
No hay datos reales, credenciales, dumps ni claves TLS incluidos en estas evidencias.

Resultado final: **826 SQLite aprobadas** (805 previas + 21 nuevas). Django check
sin incidencias. La línea «PENDIENTE: faltan binarios» del log pertenece a una prueba
negativa que simula su ausencia; no describe el entorno ni el ensayo PG17.12 aprobado.
