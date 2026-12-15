# F10.2C.2 · Consolidación académica y administrativa

## Cambios funcionales

| Incidencia | Alcance |
|---|---|
| INC-001 | Bajas, reactivaciones y eliminación de errores con motivo y confirmación. Protección del último administrador, revocación de sesiones y bloqueo de eliminación por dependencias. |
| INC-002 | Bitácora institucional con filtros, búsqueda, detalle, paginación y CSV. Los eventos de las operaciones instrumentadas se guardan en la misma transacción. |
| INC-007 | Catálogo sin ciclo obligatorio. Las ofertas nuevas requieren programación confirmada, seis materias distintas y asignaciones docentes. Los planes y cursos históricos se conservan. |
| INC-008 | Fotografías opcionales con vista previa, sustitución, retiro y acceso privado desde el expediente. |
| INC-009 | Calendario de seis meses consecutivos, vencimiento del día 1 al 28, referencias de conceptos, vista previa y protección histórica. |
| INC-010 | Un cargo de matrícula y seis mensualidades, según las tarifas versionadas aplicables a la fecha de emisión. |
| INC-011 | Correlativo anual en el servidor, protección al reenviar altas y conservación del código histórico. |
| INC-012 | Centro de configuración y preparación semestral por ciclo con estados derivados de la programación, tarifas y calendario persistidos. |

## Configuración semestral

1. Dirección abre **Configuración institucional**, crea el período con las fechas académicas, guarda seis materias y confirma el plan con los docentes asignados.
2. Dirección programa las tarifas de matrícula y mensualidad de **USD 10.00** desde la vigencia aprobada.
3. Dirección o Administración configura el calendario. Selecciona el ciclo, la emisión dentro del período, la fecha de vencimiento de matrícula y el primer mes. Dirección puede ajustar el día mensual. El valor inicial es **10**. La vista previa muestra las siete obligaciones y **USD 70.00** a las tarifas iniciales.
4. Secretaría registra al estudiante y lo matricula cuando la preparación esté completa. Los cobros se registran desde una caja propia abierta según las reglas vigentes. La solvencia depende del vencimiento y las coberturas aplicables a la fecha de consulta.
5. Si un ciclo tiene un calendario histórico con cinco mensualidades y registros asociados, conserve el calendario y su historial. Oriente las nuevas altas al período y la programación que Dirección autorice con la estructura actual. Cuando el calendario de cinco meses carece de matrículas, Dirección o Administración puede reemplazarlo explícitamente.

El primer vencimiento queda condicionado a la fecha de emisión. Los días 29 a 31 quedan fuera de la configuración mensual para usar fechas válidas en febrero. Los vencimientos pueden continuar después del cierre académico. Las pruebas locales cubren un semestre del 3 de enero al 3 de junio que cobra la sexta mensualidad el 10 de junio.

## Permisos

| Acción | Dirección | Administración | Secretaría |
|---|---|---|---|
| Confirmar programación y publicar tarifas | Sí | Consulta de tarifas | Consulta de tarifas |
| Consultar catálogo de materias | Sí | Sí | |
| Añadir materias al catálogo | | Sí | |
| Configurar calendario | Sí | Sí | Consulta |
| Ajustar el día mensual | Sí | | |
| Registrar expediente y gestionar fotografía | Sí | Sí | Sí |
| Dar de baja o reactivar un expediente | Sí | Sí | Sí |
| Administrar estado de cuentas, docentes, materias y catálogos | | Sí | |
| Eliminar un registro erróneo sin dependencias | | Sí | |
| Consultar y exportar bitácora | Sí | Sí | |
| Ejecutar cobros | | Sí | Sí |

Docencia conserva el alcance de sus asignaciones. El portal conserva el alcance del expediente propio y la evaluación canónica de solvencia. Las fotografías se entregan solo a las cuentas con acceso institucional a expedientes.

## Persistencia y actualización

- `academico.0004` incorpora el correlativo por año, la reserva de un alta y la fotografía privada. El correlativo se reconcilia con los códigos anteriores al inicializar cada año. El alta y el avance del correlativo comparten transacción. Los registros eliminados conservan la reserva consumida y el correlativo avanzado.
- `academico.0005` permite guardar materias sin clasificación de ciclo. La columna antigua se conserva para compatibilidad y documentación histórica. La selección actual usa la programación, y la letra del código de materia se conserva.
- `financiero.0008` vincula las claves institucionales a conceptos por identificador. La migración vincula los conceptos históricos inequívocos y deja las ambigüedades para revisión.
- `core.0002` crea la bitácora. El rol web PostgreSQL tiene lectura e inserción y carece de permisos para actualizar, borrar o truncar la tabla. El actor histórico se guarda por identificador, cuenta y rol. Los cambios anteriores a la instalación conservan sus auditorías de origen. El registro central guarda cambios explícitamente permitidos y omite el binario de la fotografía, las credenciales y los datos de sesión.
- La operación normal usa el rol web limitado. En una actualización local, un propietario separado aplica las migraciones y vuelve a aplicar las ACL revisadas. El ensayo compara matrículas, inscripciones, obligaciones y pagos antes y después.

### Fotografías y respaldos

El servidor detecta JPEG, PNG y WebP por contenido. Admite hasta 5 MiB de entrada y rechaza imágenes animadas, corruptas o superiores a 4096 píxeles por lado o 12 megapíxeles. El JPEG resultante usa hasta 512 píxeles por lado, contiene únicamente píxeles y tiene un máximo de 256 KiB.

| Estudiantes con fotografía | Tope del contenido de imagen |
|---:|---:|
| 100 | 25 MiB |
| 500 | 125 MiB |
| 1000 | 250 MiB |

El motor añade su sobrecarga normal de almacenamiento. PostgreSQL guarda los bytes en la tabla privada `academico_fotoestudiante`. Para recuperación, restaure un respaldo completo en un destino aislado, verifique la foto vinculada y reaplique permisos y configuración del destino. En la prueba local, PostgreSQL devolvió la misma huella binaria antes y después del respaldo y restauración.

### Escenarios DEMO

- `--limpia` inicia con la nómina autorizada y los catálogos, sin tarifas con vigencia inventada. La fecha de ejecución es la real.
- La DEMO completa incluye 40 matrículas de 2027 con **280 obligaciones** y 40 matrículas históricas con **240 obligaciones**. La fecha de evaluación de paridad es el **25 de marzo de 2027**. Se mantienen los antecedentes de 2026 a sus importes de prueba históricos.
- Las pruebas PostgreSQL usan infraestructura local descartable. El arranque de práctica en Windows se realiza con SQLite y conserva la nómina privada.

El [manual de Windows](../despliegue/F102B_Windows.md) describe la rama, el entorno virtual y la recuperación privada de las claves después de reiniciar. Las [evidencias del recorrido](../evidencias/F102C2/) se obtuvieron con la aplicación en ejecución y datos ficticios.

## Resultado de la verificación

- SQLite en memoria. **861 pruebas aprobadas**, con cero fallos, errores u
  omisiones reportadas por el runner Django. La comprobación de arranque
  incluida en esa batería informó que el lanzador de PostgreSQL por socket
  no tenía los binarios nativos requeridos en el host.
- PostgreSQL 17.12 en Docker local. Pasaron las comprobaciones dirigidas
  de instalación, actualización, rol limitado, 12 registros concurrentes,
  revocación de sesión, respaldo y restauración, paridad y el comando
  integrado de matrícula, pago idempotente, asistencia, calificación
  provisional, solvencia y permisos. La batería privada completa por
  socket Unix queda fuera de la cobertura comprobada.
- La aceptación manual institucional y la ejecución del manual en Windows 11
  quedan a cargo del responsable. El ensayo automatizado usó Linux.
