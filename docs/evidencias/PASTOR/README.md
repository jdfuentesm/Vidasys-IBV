# Pastor Principal — Validación de cierre

- [Única regresión integral final](pruebas.txt): 803 pruebas, incluidas 20 específicas.
- [Navegador](navegador.json): 12 pantallas, escritorio/tableta/móvil, con/sin JS;
  CSV e impresión agregados, rutas ajenas 403, escritura 405, filtros estrictos y teclado.
- Capturas: [390 px](panel-390.png), [768 px](panel-768.png), [1366 px](panel-1366.png).
- [Integridad F7.1](integridad_F71.json): semilla 711, referencia 2026-11-22,
  conteos/huella originales y 619 comprobaciones; 2764/86/2678/1952 conservados.

La consulta del navegador usa el reloj real: coberturas que ya iniciaron pueden diferir
del día de referencia. Se comparó con F7 al mismo reloj. No se modificó la semilla.
Datos ficticios, sin credenciales o tokens. No certifica accesibilidad con usuarios,
paridad nativa ni concurrencia PostgreSQL. [Manual](../../manuales/supervision_pastor.md).
