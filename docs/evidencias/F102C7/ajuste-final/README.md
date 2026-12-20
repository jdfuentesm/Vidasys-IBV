# F10.2C.7 — Ajuste final de estados y decimales

Verificación con Chromium 156 sobre una DEMO local con datos sintéticos, a 1366 × 768 y zoom del 100 %.

- [Curso activo en modo normal. Pendiente y Provisional](estados-en-curso.png)
- [Curso finalizado en modo normal. Aprobada, Reprobada e Inasistencia](estados-de-cierre.png)
- [Detalle de reprobación académica](motivo-academico.png)
- [Detalle de inasistencia y motivo registrado](motivo-inasistencia.png)
- [Decimales de los nueve componentes en modo ampliado](decimales-modo-ampliado.png)

El botón de cada estado abre su detalle. Enter lo activa, el foco pasa a **Cerrar** y Escape devuelve el foco a la etiqueta de origen. Se comprobaron los cinco estados, la actualización de la vista previa, la conservación de cambios y el guardado por lote. El valor de mayor longitud ensayado fue 100.00.

El encabezado se mantuvo en 37 px y las filas ordinarias en 44 px. Los campos son de 48 × 30 px y, con al menos diez estudiantes, se mantienen ocho filas completas en el modo ampliado.

La prueba de regresión del libro en Chromium aprobó geometría, edición, guardado y concurrencia. SQLite aprobó las 53 pruebas dirigidas de calificaciones, presentación docente e incidencia de cierre.

    python manage.py test --settings=simulacion.settings academico.tests.CalificacionesTests academico.test_presentacion_docente.LibroPresentacionF84Tests academico.test_incidencia_cierre.IncidenciaCierreTests
