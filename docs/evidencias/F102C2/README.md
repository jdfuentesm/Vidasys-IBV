# Evidencias F10.2C.2

Las capturas proceden de Chromium en la DEMO limpia con nómina y fotografía
sintéticas. El proceso usa las pantallas institucionales y credenciales
temporales generadas durante el arranque.

| Evidencia | Comprobación |
|---|---|
| `01-centro.png` y `01-catalogo.png` | Centro institucional y 24 materias del catálogo |
| `02-programacion.png`, `03-tarifas.png` y `05-preparacion.png` | Oferta confirmada, dos tarifas de USD 10.00 y estado preparado |
| `04-calendario-vista-previa.png` | Una matrícula, seis mensualidades y USD 70.00. El último vencimiento queda después del cierre académico |
| `06-registro-fotografia.png` y `07-expediente.png` | Vista previa del archivo y código asignado en el expediente |
| `08-matricula.png`, `09-estado-de-cuenta.png`, `13-recibo.png` y `14-saldo-60.png` | Inscripciones, USD 70.00 emitidos, USD 10.00 cobrados y USD 60.00 pendientes |
| `10-baja.png`, `10-reactivar.png`, `11-auditoria.png` y `12-movil.png` | Operaciones administrativas, bitácora y navegación a 390 píxeles |

`paridad.json` reúne los diez indicadores idénticos de SQLite y PostgreSQL
17.12. La DEMO completa pasó 659 comprobaciones e incluye 280 obligaciones
de 2027 y 240 históricas.

El ensayo PostgreSQL incluyó instalación limpia, migración desde
`dd4c4e9`, comparación de huellas de matrículas, inscripciones, obligaciones
y pagos históricos, TLS con rol web limitado, 12 altas concurrentes, la
prohibición de modificar la bitácora con dicho rol y la restauración de una
fotografía con contenido binario idéntico. También se probaron los seis
roles, las asignaciones docentes, consulta del portal, restricción por
insolvencia y eliminación de un expediente sin dependencias. Los registros
con historia conservaron sus datos al rechazarse su eliminación.

El recorrido visual se ejecutó en Linux. Windows 11 cuenta con instrucciones
para reutilizar el checkout, el entorno virtual y la nómina existentes.
