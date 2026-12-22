from datetime import date

from django.contrib.admin.models import LogEntry
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from academico import flujo, planes
from academico.models import (CicloAcademico, Curso, Estudiante, InscripcionCurso, Maestro,
                              Materia, Matricula)
from core.models import Usuario
from financiero import calendario
from financiero.models import ConceptoCobro, Obligacion
from simulacion.tarifas import historicas


class PlanAcademicoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.directora = Usuario.objects.create_user('direccion', 'direccion@example.test',
                                                    rol='DIRECTORA', debe_cambiar_password=False)
        cls.usuario_docente = Usuario.objects.create_user('docente', 'docente@example.test',
                                                          rol='MAESTRO', debe_cambiar_password=False)
        cls.docente = Maestro.objects.create(usuario=cls.usuario_docente, nombres='Docente',
                                             apellidos='Prueba', pais='SV', estado='ACTIVO')
        cls.materias = [Materia.objects.create(
            codigo_materia=f'P{n}', nombre=f'Materia {n}', numero_ciclo_formativo=2, estado='ACTIVA',
        ) for n in range(6)]
        cls.estudiante = Estudiante.objects.create(
            codigo_estudiante='E', nombres='Prueba', apellidos='Ficticia',
            fecha_ingreso=date(2027, 1, 1), estado='ACTIVO',
        )

    def abrir(self, numero=2, mes=1):
        return planes.abrir_periodo(actor=self.directora, ciclo=CicloAcademico(
            nombre='Período', numero_ciclo=numero, anio=2027, fecha_inicio=date(2027, mes, 1),
            fecha_fin=date(2027, mes + 5, 28),
        ))

    def filas(self):
        return [{'materia': materia.pk, 'maestro': self.docente.pk,
                 'modalidad': 'PRESENCIAL', 'horario': 'Jueves'} for materia in self.materias]

    def confirmar(self, plan):
        planes.guardar_borrador(actor=self.directora, ciclo_id=plan.ciclo_id,
                                filas=self.filas(), revision=plan.revision)
        return planes.confirmar(actor=self.directora, ciclo_id=plan.ciclo_id, revision=plan.revision + 1)

    def test_direccion_exclusiva_y_formulario_borrador(self):
        self.client.force_login(self.usuario_docente)
        self.assertEqual(self.client.get(reverse('planes_academicos')).status_code, 403)
        plan = self.abrir()
        with self.assertRaises(PermissionDenied):
            planes.confirmar(actor=self.usuario_docente, ciclo_id=plan.ciclo_id, revision=1)
        self.client.force_login(self.directora)
        enlace = reverse('plan_periodo', args=[plan.ciclo_id])
        self.assertContains(self.client.get(enlace), 'Borrador')
        datos = {'accion': 'guardar', 'revision': 1, 'form-TOTAL_FORMS': 6, 'form-INITIAL_FORMS': 0,
                 'form-0-materia': self.materias[0].pk, 'form-0-maestro': self.docente.pk,
                 'form-0-modalidad': 'PRESENCIAL'}
        self.assertRedirects(self.client.post(enlace, datos), enlace)
        plan.refresh_from_db()
        self.assertEqual(len(plan.asignaciones), 1)

    def test_rechaza_filas_duplicadas_borrador_incompleto_y_revision_obsoleta(self):
        plan = self.abrir()
        with self.assertRaisesMessage(ValidationError, 'seis materias distintas'):
            planes.guardar_borrador(actor=self.directora, ciclo_id=plan.ciclo_id,
                                    filas=[self.filas()[0]] * 6, revision=1)
        with self.assertRaisesMessage(ValidationError, 'confirmar la programación'):
            flujo.cursos_del_ciclo(plan.ciclo)
        with self.assertRaises(ValidationError):
            planes.confirmar(actor=self.directora, ciclo_id=plan.ciclo_id, revision=1)
        self.confirmar(plan)
        with self.assertRaises(ValidationError):
            planes.guardar_borrador(actor=self.directora, ciclo_id=plan.ciclo_id,
                                    filas=self.filas(), revision=1)
        self.assertEqual(LogEntry.objects.filter(user=self.directora).count(), 3)

    def test_distintos_periodos_conservan_cursos_y_permiten_reasignar_materia(self):
        previo = self.confirmar(self.abrir())
        siguiente = self.confirmar(self.abrir(mes=7))
        otro_ciclo = self.confirmar(self.abrir(numero=4, mes=7))
        for plan in (previo, siguiente, otro_ciclo):
            self.assertEqual(len(flujo.cursos_del_ciclo(plan.ciclo)), 6)
        curso = previo.ciclo.cursos.first()
        curso.horario = 'Martes'
        with self.assertRaises(ValidationError):
            curso.save()
        with self.assertRaises(ValidationError):
            curso.delete()
        curso.refresh_from_db()
        self.assertEqual(curso.horario, 'Jueves')
        self.assertEqual(self.materias[0].numero_ciclo_formativo, 2)

    def test_matricula_repite_reprobada_y_conserva_aprobacion_y_obligaciones(self):
        previo = self.confirmar(self.abrir(numero=1))
        nuevo = self.confirmar(self.abrir(mes=7, numero=1))
        Materia.objects.filter(cursos__ciclo=previo.ciclo).update(numero_ciclo_formativo=1)
        Curso.objects.filter(ciclo=previo.ciclo).update(estado='FINALIZADO')
        matricula_antigua = Matricula.objects.create(
            estudiante=self.estudiante, ciclo=previo.ciclo, estado='ACTIVA',
            numero_matricula='ANTERIOR', fecha_matricula=date(2027, 1, 1),
        )
        cursos = list(previo.ciclo.cursos.order_by('materia_id'))
        for curso, estado in zip(cursos, ('APROBADA', 'REPROBADA_ACADEMICAMENTE')):
            InscripcionCurso.objects.create(matricula=matricula_antigua, curso=curso,
                                           estado=estado, fecha_inscripcion=date(2027, 1, 1),
                                           fecha_cierre=date(2027, 6, 1))
        conceptos = [ConceptoCobro.objects.create(nombre=n, estado='ACTIVO')
                     for n in ('MATRICULA', 'MENSUALIDAD')]
        from financiero.models import ReferenciaConcepto
        from simulacion.tarifas import historicas
        for concepto in conceptos:
            ReferenciaConcepto.objects.create(clave=concepto.nombre, concepto=concepto)
        historicas(conceptos, self.directora, nuevo.ciclo.fecha_inicio)
        calendario.guardar(nuevo.ciclo, {
            'version': 3, 'semestre': 8, 'emision': '2027-07-01', 'matricula': '2027-07-01',
            'meses': [f'2027-{m:02}' for m in range(8, 13)],
            'concepto_matricula': conceptos[0].pk, 'concepto_mensualidad': conceptos[1].pk,
        })
        datos = dict(estudiante=self.estudiante, ciclo=nuevo.ciclo, numero_matricula='NUEVA',
                     fecha_matricula=date(2027, 7, 1))
        matricula, inscripciones, creada = flujo.matricular(**datos)
        self.assertTrue(creada)
        self.assertEqual(len(inscripciones), 5)
        materias = {i.curso.materia_id for i in inscripciones}
        self.assertNotIn(cursos[0].materia_id, materias)
        self.assertIn(cursos[1].materia_id, materias)
        self.assertFalse(flujo.matricular(**datos)[2])
        self.assertEqual(matricula.inscripciones.count(), 5)
        self.assertEqual(Obligacion.objects.filter(matricula=matricula).count(), 6)
        self.assertEqual(matricula_antigua.inscripciones.count(), 2)
