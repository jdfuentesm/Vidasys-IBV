# Evidencia F10.2B

## Programación e historial

La vista de Dirección abrió otro período para el ciclo II del mismo año,
guardó su borrador y confirmó seis materias desde el navegador. Las
cuentas de los otros roles recibieron 403 al entrar en programación.
La captura usa una nómina sintética de pruebas.

Las pruebas dirigidas comprobaron la validación de seis materias distintas,
la revisión obsoleta, los permisos, la conservación del histórico y el
reintento de una matrícula sin nuevas obligaciones. El ejemplo de matrícula
repite una materia reprobada y omite otra aprobada en el período anterior.

## Instalación y actualización PostgreSQL

Se ensayaron una instalación limpia y una actualización local en PostgreSQL
17.12. El esquema anterior se instaló desde la base F10, cuyos archivos de
migración y SQL coinciden con los de la rama institucional publicada.
La migración nueva conservó las 40 matrículas, 240 inscripciones y 240
obligaciones del ensayo. Después, en una transacción de verificación,
se confirmó un segundo período del mismo ciclo y año y se compararon
los identificadores, docentes y materias de los cursos anteriores.

La carga completa se ejecutó bajo TLS `verify-full` y el rol web limitado.
Las pruebas rechazaron un marcador erróneo, el nombre de base institucional,
`sslmode=require` y una segunda carga. Se comprobó el acceso web local con
ocho cuentas y los seis roles, incluyendo cambio obligatorio de contraseña
en PostgreSQL y una respuesta correcta de `/healthz/`.

## Paridad

[paridad.json](paridad.json) contiene el resultado idéntico de ambos motores
al 25 de marzo de 2027. Se compararon diez indicadores, incluidas huellas
de inscripciones, componentes de notas, saldos por obligación y totales
de reportes académicos y financieros. PostgreSQL usó secuencias desplazadas
para verificar independencia de identificadores. Se obtuvieron 80
matrículas, 24 cursos, 172 pagos, 13 cajas, 31 estudiantes solventes y
9 insolventes. Entre los cuatro convenios hay uno cumplido y uno incumplido.

La carga fija la fecha de práctica dentro del proceso de simulación.
Las solicitudes de la aplicación PostgreSQL conservan el calendario real.
El informe de paridad compara resultados al mismo día de práctica, sin
cambiar el reloj de la base ni las reglas institucionales.
