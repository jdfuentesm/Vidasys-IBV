# Evidencia local F10

Las capturas de Chromium muestran la pantalla de ingreso a 1366 y 390 píxeles
y la cuenta de un estudiante ficticio en móvil. La comprobación de navegación
incluyó las cinco cuentas administrativas, las dos cuentas docentes que
corresponden a funciones duales y una cuenta de estudiante. Los seis roles
abrieron su página autorizada con identificación DEMO visible.

El escenario 2027 pasó 619 comprobaciones de conciliación y acceso. Incluye
40 estudiantes, 12 cursos, 240 inscripciones, 132 pagos y 31 estudiantes
solventes en la fecha simulada. La ampliación añadió 40 matrículas, 12 cursos
y 40 pagos históricos, y un convenio declarado incumplido por Dirección.

La carga base PostgreSQL se ejecutó en un contenedor local 17.12, con
`verify-full`, CA de pruebas y las ACL del rol web. Se verificaron 55
cuentas, 24 materias, 40 matrículas y 240 obligaciones. Se rechazaron la
repetición de carga, la identidad incorrecta, la base institucional y
`sslmode=require`.

Las capturas deliberadamente omiten personal identificable y credenciales.
El manual está en [F10_demo_institucional.md](../../despliegue/F10_demo_institucional.md).
