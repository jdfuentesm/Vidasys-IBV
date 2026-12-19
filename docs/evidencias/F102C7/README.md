# F10.2C.7 — Evidencia del libro de calificaciones

Las capturas corresponden a Chromium con zoom del 100 % y densidad de píxel de 1, sobre una DEMO local con datos sintéticos. Cada captura conserva el viewport completo. En la versión base se desplazó la página hasta el libro para mostrar la cuadrícula.

| Medición a 1366 × 768 | Base | Corrección |
|---|---:|---:|
| Altura del encabezado | 63,98 px | 37 px |
| Altura de una fila | 73,89 px | 44 px |
| Filas completas al abrir un grupo de al menos 10 estudiantes, modo normal | 0 | 6 |
| Filas completas al abrir un grupo de al menos 10 estudiantes, modo ampliado | — | 8 |

Los campos numéricos miden 46 × 30 px. A 1920 × 1080 se ven 12 filas completas para grupos de 30 y 50 en ambos modos. Se midieron las combinaciones de resoluciones, modos y tamaños de grupo de 1, 10, 30 y 50 estudiantes. A 390 px se comprobó la vista individual para los cuatro tamaños de grupo.

## Capturas

- [Base a 1366 × 768](01-antes-1366.png)
- Grupo de 1 a 1366 × 768. [Normal](1366-1-normal.png) · [Ampliado](1366-1-ampliado.png)
- Grupo de 10 a 1366 × 768. [Ampliado](1366-10-ampliado.png)
- Grupo de 30 a 1366 × 768. [Normal](1366-30-normal.png) · [Ampliado](1366-30-ampliado.png)
- Grupo de 50 a 1366 × 768. [Normal](1366-50-normal.png) · [Ampliado](1366-50-ampliado.png)
- Grupo de 50 a 1920 × 1080. [Ampliado](1920-50-ampliado.png)
- Grupo de 50 a 390 px. [Vista individual](390-50-individual.png)
- [Mediciones del commit base](mediciones-base.json) · [Mediciones de la corrección](mediciones.json)

## Verificación funcional

- Chromium verificó el desplazamiento interno, la fijación de encabezado e identificación, el acceso a los campos con Tab y la ausencia de desbordamiento de la página y de recorte en las celdas de total y estado.
- Se editaron los nueve componentes, incluido el valor cero. Las observaciones y los cambios pendientes persistieron al filtrar, cambiar de modo y redimensionar la ventana. Se guardó un lote de 50 estudiantes y se rechazó un guardado desactualizado desde otra pestaña.
- Se verificó la edición de escritorio y el panel nativo de observaciones con JavaScript desactivado.
- SQLite aprobó las 879 pruebas de la batería completa.
- PostgreSQL 17.12 local aprobó 48 pruebas dirigidas de calificaciones y presentación docente con el rol web limitado.

La reproducción local no alcanzó la altura de aproximadamente 360 px comunicada para Windows. La aceptación definitiva se realiza en Windows 11 según las [instrucciones de actualización](../../F10.2C.7/README.md).
