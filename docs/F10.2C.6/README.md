# F10.2C.6 — Operación académica y control temporal

| Incidencia | Diagnóstico | Solución |
|---|---|---|
| INC-019 | La matrícula recibía una referencia UUID poco práctica para dictar. | El servidor genera MAT-AAAA-SS-NNNN mediante una reserva transaccional compartida por año y semestre. |
| INC-020 | Los componentes de cada estudiante ocupaban un bloque vertical. | El libro tiene tabla compacta con campos por columna, encabezados fijos, búsqueda y vista individual. Ambas vistas editan los mismos campos del lote. |
| INC-021 | La confirmación y el historial carecían de un documento por matrícula. | La ficha reúne fotografía privada, datos del expediente, inscripciones y obligaciones de una matrícula específica. |
| INC-022 | El reloj del generador era fijo para las pruebas manuales. | La DEMO tiene un reloj persistente y compartido. Administración puede moverlo mediante un formulario confirmado y auditado. |

## Matrícula y ficha

MAT-2027-01-0001 identifica la primera matrícula del semestre de enero de 2027. El valor 02 identifica agosto. El año y el semestre se toman del ciclo y de su calendario financiero autorizado. Los correlativos se muestran con al menos cuatro dígitos. La reserva, inscripción y generación de cargos quedan en la misma transacción. Los reintentos conservan la referencia, el código permanente del estudiante y la clave técnica.

Las matrículas históricas conservan su número original, incluidas las referencias UUID. Se evaluó una numeración pública complementaria. Los calendarios anteriores pueden carecer de un semestre inequívoco y los documentos emitidos remiten al número original. Se reservó el formato legible para nuevas matrículas. Si ya existe una referencia legible en el semestre, la reserva continúa después del mayor número encontrado.

**Imprimir ficha de matrícula** está en la confirmación y en el historial del expediente. La ficha muestra contacto disponible, ciclo, docentes, horarios y obligaciones registradas. Los descuentos reflejan los importes guardados. Los compromisos de cobertura se consultan en el estado de cuenta. Los derechos de graduación se muestran cuando se emitieron para esa matrícula. La ficha incorpora espacios de firma y utiliza carta vertical. Secretaría, Dirección y Administración conservan los permisos del expediente.

## Libro de calificaciones

En **Tabla compacta**, desplace las columnas con la identificación fija y recorra los campos con Tab. **Estudiante individual** muestra los mismos controles para una persona y es la vista inicial en móvil. Cambiar de vista, buscar o redimensionar conserva las entradas. El servidor valida y guarda el lote completo con las versiones, límites, permisos y reglas existentes.

## Control temporal

1. Ingrese como Administrador de la DEMO y elija **Control temporal de la DEMO** en la franja superior.
2. Revise la hora real y la fecha efectiva. En una DEMO limpia puede establecer libremente la fecha inicial antes de registrar operaciones.
3. Seleccione un día, una semana, un mes, una fecha exacta o el inicio o cierre del ciclo. Confirme y aplique.
4. Verifique la fecha efectiva compartida y el historial. La auditoría muestra la cuenta, el instante técnico y las fechas simuladas anterior y nueva.

El reloj usa America/El_Salvador y permanece fijo hasta el siguiente cambio. Cuando existen operaciones, el control permite avanzar. Volver a una fecha anterior requiere una DEMO nueva o una restauración coherente. La modalidad SQLite pierde los datos y su reloj al detener el proceso. La completa empieza en la fecha de referencia de su escenario.

El reloj se habilita en los perfiles autorizados de capacitación. PostgreSQL verifica la base y el rol de capacitación y fija la fecha operativa en la transacción, donde la usan las funciones canónicas. El perfil institucional rechaza la activación. Sesiones, firmas, expiraciones, contadores de seguridad y las marcas técnicas de auditoría usan el reloj real. La ruta exige Administrador activo, revisión de la fila, confirmación y protección CSRF.

## Conservación y límites

Las migraciones incorporan el correlativo y la fila del reloj, cambian valores predeterminados de fechas de negocio y adaptan las funciones PostgreSQL del destino de capacitación. Las obligaciones, documentos, claves y referencias existentes se conservan. Para actualizar un destino PostgreSQL de capacitación autorizado, el propietario aplica las migraciones y revisa los privilegios de las tablas nuevas antes de arrancar el rol web.

El recorrido de agosto de 2027 a junio de 2029 terminó los 24 cursos y registró cuatro matrículas con el mismo código permanente. El sistema dispone del cierre de curso y la matrícula posterior. Una transición independiente a ciclo CERRADO y una promoción automática quedan fuera del flujo existente. El recorrido utilizó las 24 aprobaciones, la matrícula del siguiente período y la emisión autorizada de graduación. Se emitieron USD 270.00 brutos, se cobraron USD 55.00 y quedaron USD 215.00 pendientes.

## Actualización y arranque en Windows 11

Ejecute estos comandos en PowerShell.

    Set-Location C:\Proyectos\vidasys-ibv
    git status --short
    git fetch origin refs/heads/fase-10-demo-institucional:refs/remotes/origin/fase-10-demo-institucional
    git switch fase-10-demo-institucional
    git merge --ff-only origin/fase-10-demo-institucional
    git log -1 --format='%H %s'
    $env:F10_NOMINA_ARCHIVO = Join-Path $env:LOCALAPPDATA 'VidaSYS-Demo-Privado\personal.json'
    .\.venv\Scripts\python.exe .\iniciar_demo_institucional.py --limpia

Abra http://127.0.0.1:8000/ y consulte el archivo privado de credenciales que indica la consola. Para la DEMO completa, detenga la limpia con Ctrl+C y ejecute el siguiente comando.

    .\.venv\Scripts\python.exe .\iniciar_demo_institucional.py

Agregue --comprobar a cualquiera de los comandos para validar y salir. Se reutilizan el entorno virtual y la nómina privada existentes.

[Capturas y resultados de verificación](../evidencias/F102C6/README.md)
