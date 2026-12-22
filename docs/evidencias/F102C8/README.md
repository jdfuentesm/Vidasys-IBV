# Evidencias F10.2C.8

Datos sintéticos, nómina ficticia y conexiones locales. Las capturas corresponden a Chromium a escala 100 %.

- [Vista previa del lote de 119 antecedentes a 1366 × 768](01-importacion-1366.png)
- [Resultado de validación por Dirección a 1366 × 768](02-direccion-1366.png)
- [Registro de saldo por Secretaría en móvil de 390 px](03-secretaria-390.png)
- [Estado de cuenta con saldo inicial cobrable sin vencimiento a 1366 × 768](04-cuenta-1366.png)
- [Consulta del expediente propio en móvil de 390 px](05-portal-estudiante-390.png)
- [Historial de decisiones de continuidad a 1366 × 768](06-continuidad-1366.png)
- [Cuenta tras la matrícula con USD 55 ordinarios y USD 20 históricos](07-matricula-y-saldo-1366.png)

La prueba de Chromium recorrió la descarga de la plantilla, importación, confirmación, consulta por Administración, validación por Dirección, registro por Secretaría y rechazo de acceso docente al módulo. En móvil se comprobó también el vínculo manual de una cuenta de estudiante, el cambio de clave y la consulta del expediente propio. El enlace a un expediente ajeno devolvió 403. Dirección registró un rechazo y una autorización posterior para un estudiante con una materia reprobada. Secretaría verificó el rechazo de la matrícula y su registro después de la autorización.

En PostgreSQL 17.12 local se ensayó la instalación en una base vacía y la actualización de un esquema del commit base. Una obligación anterior de USD 27,75 conservó sus valores. El respaldo posterior recuperó esa obligación, una obligación inicial de USD 20 sin vencimiento y un reconocimiento validado sin nota. Las consultas al original y al restaurado devolvieron los mismos datos. Se utilizaron conexiones verificadas y un rol de aplicación sin privilegios de propietario. Dos pares de solicitudes concurrentes, uno de antecedentes y otro de saldos, confirmaron únicamente la primera revisión de cada registro.

La modalidad local de aceptación genera diez expedientes ficticios, dos planes con seis cursos cada uno y un Excel de 119 antecedentes. La verificación inicial mostró cero matrículas y cero cobros.

| Verificación | Resultado |
|---|---|
| Batería completa SQLite | 887 pruebas aprobadas |
| Regresión dirigida de reportes, antecedentes y graduación en SQLite | 66 pruebas aprobadas |
| Batería dirigida de F10.2C.8 en PostgreSQL 17.12 con rol web | 8 pruebas aprobadas |
| PostgreSQL local | Instalación limpia, actualización, conservación, restauración y dos verificaciones de concurrencia aprobadas |
| Arranque local en memoria | Continuidad, limpia y completa comprobadas |
| Chromium | Siete capturas a 1366 × 768 y 390 × 844. Matriculación, control de continuidad, cuenta y consulta propia comprobadas con roles separados. |

La batería SQLite no dispuso de los binarios de PostgreSQL en el PATH del proceso. Las verificaciones nativas indicadas en la tabla se ejecutaron independientemente contra el servidor local PostgreSQL 17.12.
