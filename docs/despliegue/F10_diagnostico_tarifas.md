# Diagnóstico de tarifas de matrícula y mensualidad

La tarifa institucional comunicada es **USD 10.00 de matrícula y
USD 10.00 por mensualidad**. El flujo de emisión inspeccionado en esta
rama asigna **USD 20.00 por cada obligación**. Una matrícula y cinco
mensualidades suman USD 120.00 según ese flujo. Este diagnóstico se
basa en la lectura del repositorio.

| Componente | Función actual |
|---|---|
| `financiero/servicios.py`, `generar_obligaciones` | Define `Decimal('20.00')` en Python para matrícula y mensualidades cuando se crea una matrícula. |
| `financiero/views.py` y plantillas de calendario, panel financiero y matrícula | Muestran importes fijos de USD 20.00 por obligación o USD 120.00 por ciclo. |
| `financiero/forms.py` y `financiero/calendario.py` | Configuran conceptos, emisión y vencimientos. El archivo local de calendario y `CalendarioFinanciero` en PostgreSQL guardan esos parámetros. |
| Modelo `ConceptoCobro` y su formulario | Administran concepto, estado y política de abonos. Carecen de un campo de tarifa. |
| Modelo `Obligacion` y SQL de cuentas | La base conserva `monto_original` y `monto_descuento` por obligación. El saldo y las vistas operan sobre los importes registrados. |

La interfaz de calendario carece de edición de tarifas. Django Admin
permite a una cuenta con permisos editar el importe original de una
obligación individual. Ese campo corresponde al registro financiero, no
a la tarifa de futuras emisiones.

## Diseño para una intervención posterior

1. Crear un registro de tarifas por concepto y vigencia, con importe,
   fecha de efecto y trazabilidad de aprobación. Validar importes positivos,
   cobertura y ausencia de vigencias solapadas para un mismo concepto.
2. Definir la fecha que selecciona la vigencia. La fecha de emisión es
   una opción coherente con el calendario actual. Confirmar esa política
   antes de implementar el cambio.
3. Resolver la tarifa dentro de la transacción de matrícula. Copiar el
   importe a `Obligacion.monto_original` y, si se necesita trazabilidad
   adicional, guardar la referencia a la tarifa aplicada. Los cambios de
   vigencia operarían sobre emisiones nuevas y conservarían los importes
   de las obligaciones existentes.
4. Incorporar una interfaz autorizada de publicación de tarifas y calcular
   el resumen del calendario desde la misma fuente. Probar cambios de
   vigencia, reintentos de matrícula y conservación de saldos, descuentos,
   pagos y recibos históricos.
