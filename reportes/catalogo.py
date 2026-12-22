"""Catálogo institucional y permisos por reporte, compartidos por pantalla y exportación."""
ADMIN=('ADMINISTRADOR','DIRECTORA')
OPERATIVOS=ADMIN+('SECRETARIA',)
CURSOS_PROPIOS = ('MAESTRO', 'PASTOR_PRINCIPAL')
DOCENCIA=ADMIN+CURSOS_PROPIOS
CATALOGO={
 'matriculas':('Estudiantes matriculados por ciclo',OPERATIVOS,'Fecha de matrícula'),
 'inscripciones':('Materias y estudiantes inscritos',OPERATIVOS+CURSOS_PROPIOS,'Fecha de inscripción'),
 'calificaciones':('Calificaciones por materia y ciclo',DOCENCIA,'Fecha de matrícula de la inscripción'),
 'trayectoria':('Avance por ciclo y materias pendientes',OPERATIVOS,'Trayectoria vigente'),
 'graduacion':('Elegibilidad académica de graduación',('DIRECTORA',),'Cierre académico vigente'),
 'saldos-iniciales':('Saldos iniciales pendientes',OPERATIVOS,'Vencimiento original, cuando consta'),
 'asistencia':('Asistencia por curso y estudiante',DOCENCIA,'Fecha de la sesión de clase'),
 'estados':('Estado académico de inscripciones',DOCENCIA,'Fecha de matrícula de la inscripción'),
 'pagos':('Pagos recibidos por período',OPERATIVOS,'Fecha local del pago'),
 'pendientes':('Obligaciones pendientes y saldos',OPERATIVOS,'Fecha de vencimiento; saldo actual'),
 'resumen':('Resumen financiero',OPERATIVOS,'Pagos/ingresos por fecha de registro; obligaciones por vencimiento, con saldo actual'),
}
