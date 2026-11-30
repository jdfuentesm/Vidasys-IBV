# F9.3/F9.4 — Integración PostgreSQL sintética

PostgreSQL **17.12 (Debian 17.12-0+deb13u1)**, familia 17 compatible con la prevista.
Binarios extraídos de paquetes oficiales en una carpeta temporal; sin instalación global.
El índice Debian snapshot del entorno respondió 403; el repositorio oficial permitido
permitió descargar los paquetes. Docker también disponible, sin usarlo para los resultados.

## Resultados

- Instalación desde cero: histórico sintético declarado por ORM/SQL, seguido de **27
  migraciones Django reales**. Las FK históricas hacia tablas nuevas se aplican después
  de crearlas, sin `--fake` ni usar un inicializador sobre una base existente.
- Base independiente de actualización: esquema con 26 migraciones hasta financiero
  0005; SQL 25, SQL 26 y 0006 aplicados. Dos revisiones históricas y datos de **48 modelos**
  comparados antes/después: intactos. Nueva acción de incumplimiento admitida.
- **607 pruebas nativas aprobadas**, incluidas las preparadas de paridad F9.1, finanzas,
  asistencia/calificaciones, cierre/correcciones, portal, Pastor y reportes.
- **12 carreras** con dos conexiones cliente distintas y una conexión de control que
  retiene una fila hasta observar ambas esperas `Lock` en `pg_stat_activity`. Sin errores
  de interbloqueo, timeout, duplicación o saldo negativo en los escenarios ensayados.
- UNIQUE/CHECK/FK verificadas en servidor (23505/23514/23503), además de rollback real.
- F7.1: 40 estudiantes, 240 obligaciones, 132 pagos, 619 comprobaciones y 2764/86/2678/1952
  conciliados en PostgreSQL. Se mantienen sus conteos académicos y reglas.
- Regresión SQLite final independiente: **805 pruebas**, 803 previas + 2 del defecto horario.

Tres pruebas antiguas que abren otra conexión SQLite `:memory:` o exigen el nombre del
runner SQLite se excluyen **solo de la selección nativa**, sin eliminarlas ni omitirlas
en la regresión SQLite. El JSON de evidencia identifica sus nombres exactos. No se suman
los 18 casos iniciales de paridad otra vez a los 607. El mensaje PENDIENTE de la prueba
negativa «sin binarios» es una simulación de esa guarda, no el estado del entorno.

## Defectos reproducidos y corregidos

1. **Desembolso rechazado por cambio de huso**: PostgreSQL devuelve timestamptz en la
   zona institucional; la instantánea de autorización estaba en UTC. La comparación
   textual rechazaba el mismo instante. Se normaliza únicamente la fecha a UTC antes
   de comparar, conservando monto, directora, resolución y solicitud exactos. No se
   reescribe historia. Pruebas: mismo instante permitido; un segundo distinto rechazado.
2. **Saldo SQL con obligaciones anuladas**: la vista resumen sumaba cargos anulados,
   discrepando de Django/F7. SQL **26** corrige únicamente el saldo agregado, manteniendo
   columnas, firma, historia y los demás acumulados informativos. Caso comprobado:
   saldo antiguo 120, saldo canónico 100 tras anular un cargo de 20; registros intactos.

También se corrigió la adaptación del ejecutor de concurrencia al hook de fixtures de
Django 6.1 (classmethod). No era un defecto del sistema académico/financiero.

## Aislamiento y reproducción

```bash
python -B herramientas/probar_solvencia_pg.py --postgres-bin /ruta/postgresql/17/bin --integracion
```

Requiere Linux/WSL, Python/dependencias del proyecto y binarios PostgreSQL 17 instalados
o extraídos para ese sistema. No inicia el servicio del sistema, no acepta DSN/Neon,
no lee `.env`, elimina variables PG/DB heredadas y exige el marcador privado del lanzador.
Crea tres bases sintéticas en **un clúster nuevo temporal**, socket Unix privado, sin TCP.
El rol de aplicación no es superusuario, no crea bases/roles ni replica o evade RLS.
Solo el creador privado trunca fixtures entre casos; ese permiso no se da a la aplicación.
Se detiene el clúster y se descarta su directorio incluso ante fallos. Fsync desactivado
solo en este ensayo: no se certifica recuperación ante cortes de energía.

La guarda habitual del generador F7.1 sigue exigiendo SQLite en memoria. El ejecutor
nativo la sustituye únicamente dentro de su proceso y tras comprobar la base sintética;
no se añadió una vía PostgreSQL al lanzador ordinario. Contraseñas aleatorias de ensayo
no se imprimen ni se guardan en evidencias.

## Rendimiento y pendientes reales

Once consultas de pantallas con 40 estudiantes, Django Client y socket local. El libro
cerrado mantiene 172 consultas (~122 ms en la muestra final), frente a 9 en el activo.
Se conserva como deuda para mayor volumen/latencia; no se inició optimización general.
Los tiempos finales y consultas están en [evidencia](../evidencias/F93_F94/resultado_postgresql.json).
No son un SLA ni una medición de Render/Neon o del navegador.

La paridad y concurrencia representativas quedan comprobadas en este esquema sintético.
**No se certifica el DDL histórico no versionado del destino**, privilegios/triggers ajenos
al repositorio, carga productiva arbitraria, configuración HTTPS/WhiteNoise, recuperación
productiva ni aceptación con usuarios reales. Antes de publicar: contrastar el DDL destino,
ensayar incorporación SQL 25 → 26 / migración 0006 con respaldo y recuperación, revisar
seguridad/configuración web y obtener autorización de despliegue. No retirar la protección
contra migrate/flush/test de la demo ni aplicar su inicializador a una base existente.

[Pruebas, carreras e integridad](../evidencias/F93_F94/README.md).
Sin Neon, bases productivas, modificaciones a main o despliegue. Commit de integración
local; push requiere autorización separada.
