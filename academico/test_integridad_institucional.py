from datetime import date
from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from core.models import EventoAuditoria, Usuario
from demo_institucional.semilla import preparar_conceptos, preparar_materias
from financiero import calendario
from financiero.models import MovimientoCaja, Obligacion, Pago, Tarifa

from . import antecedentes, flujo, planes
from .models import (AntecedenteAcademico, CicloAcademico, CorrelativoMatricula, Curso, Estudiante,
                     InscripcionCurso, Maestro, Matricula)


class IntegridadInstitucionalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.direccion = Usuario.objects.create_user('c10-dir', 'c10-dir@example.test', rol='DIRECTORA')
        cls.secretaria = Usuario.objects.create_user('c10-sec', 'c10-sec@example.test', rol='SECRETARIA')
        cls.otra = Usuario.objects.create_user('c10-otra', 'c10-otra@example.test', rol='SECRETARIA')
        docente = Usuario.objects.create_user('c10-doc', 'c10-doc@example.test', rol='MAESTRO')
        cls.maestro = Maestro.objects.create(usuario=docente, nombres='Prueba', apellidos='Docente',
                                             pais='SV', estado='ACTIVO')
        cls.materias = list(preparar_materias().values())
        cls.conceptos = preparar_conceptos()
        for concepto, importe in zip(cls.conceptos, (5, 10, 50)):
            Tarifa.objects.create(concepto=concepto, vigencia=date(2027, 1, 4), importe=importe,
                                  responsable=cls.direccion, motivo='Tarifa de prueba')
        cls.estudiante = Estudiante.objects.create(codigo_estudiante='C10-01', nombres='Persona',
            apellidos='Ficticia', fecha_ingreso=date(2027, 1, 4), estado='ACTIVO')

    def oferta(self, ciclo, mes=1, dia=4):
        inicio = date(2027, mes, dia)
        fin = date(2027, 6, 4) if mes == 1 else date(2027, 12, 4)
        plan = planes.abrir_periodo(actor=self.direccion, ciclo=CicloAcademico(
            nombre=f'Ciclo {ciclo}', numero_ciclo=ciclo, anio=2027, fecha_inicio=inicio, fecha_fin=fin,
        ))
        filas = [{'materia': m.pk, 'maestro': self.maestro.pk, 'modalidad': 'PRESENCIAL', 'horario': ''}
                 for m in self.materias if m.numero_ciclo_formativo == ciclo]
        planes.guardar_borrador(actor=self.direccion, ciclo_id=plan.ciclo_id, filas=filas, revision=1)
        planes.confirmar(actor=self.direccion, ciclo_id=plan.ciclo_id, revision=2)
        plan.ciclo.refresh_from_db()
        calendario.guardar(plan.ciclo, {
            'version': 3, 'semestre': mes, 'emision': str(inicio), 'matricula': str(inicio),
            'meses': calendario.meses_semestre(2027, mes), 'dia_mensual': 15,
            'concepto_matricula': self.conceptos[0].pk, 'concepto_mensualidad': self.conceptos[1].pk,
        })
        return plan.ciclo

    def registrar(self, materia, estado='APROBADA', periodo='2026-2'):
        reconocida = estado == 'APROBADA'
        return antecedentes.registrar_antecedente(self.secretaria, self.estudiante, dict(
            materia=materia, ciclo_original=materia.numero_ciclo_formativo, periodo_original=periodo,
            intento=1, modalidad='RECONOCIDO' if reconocida else 'DETALLADO',
            nota_final=None if reconocida else Decimal('54.25'), resultado=estado,
            referencia='Acta ficticia', motivo_reconocimiento='Certificación ficticia' if reconocida else '',
            observaciones='',
        ))

    def acreditar(self, hasta, omitir=None):
        for materia in self.materias:
            if materia.numero_ciclo_formativo <= hasta and materia != omitir:
                fila = self.registrar(materia)
                antecedentes.resolver(self.direccion, fila, 1, 'VALIDADO', '')

    def matricular(self, ciclo, actor=None):
        return flujo.matricular(estudiante=self.estudiante, ciclo=ciclo, fecha_matricula=ciclo.fecha_inicio,
                                actor=actor or self.secretaria)

    def test_tres_envios_dos_cuentas_equivalencia_y_manipulacion(self):
        self.acreditar(1)
        principal, alterno, cuarto = self.oferta(2), self.oferta(2, dia=5), self.oferta(4)
        matricula, inscripciones, creada = self.matricular(principal)
        self.assertTrue(creada)
        self.assertEqual(len(inscripciones), 6)
        for actor in (self.secretaria, self.otra):
            repetida, _, creada = self.matricular(principal, actor)
            self.assertEqual(repetida.pk, matricula.pk)
            self.assertFalse(creada)
        for oferta in (alterno, cuarto):
            with self.assertRaisesMessage(ValidationError, 'ya tiene una matrícula'):
                self.matricular(oferta, self.otra)
        self.client.force_login(self.otra)
        url = reverse('estudiante_matricular', args=[self.estudiante.pk])
        self.assertContains(self.client.post(url, {'ciclo': cuarto.pk, 'fecha_matricula': cuarto.fecha_inicio}),
                            'ya tiene una matrícula')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Matricula.objects.create(estudiante=self.estudiante, ciclo=alterno, estado='ACTIVA',
                                     fecha_matricula=alterno.fecha_inicio, numero_matricula='DIRECTA-C10')
        self.assertEqual(Matricula.objects.count(), 1)
        self.assertEqual(InscripcionCurso.objects.count(), 6)
        self.assertEqual(Obligacion.objects.count(), 6)
        self.assertEqual(sum(o.monto_original for o in Obligacion.objects.all()), Decimal('55.00'))
        self.assertEqual(CorrelativoMatricula.objects.get(periodo='2027-01').ultimo, 1)
        from .trayectoria import Trayectoria
        self.assertEqual(Trayectoria(self.estudiante, principal.fecha_inicio).resumen()['siguiente'], [])
        self.assertFalse(Pago.objects.exists())
        self.assertFalse(MovimientoCaja.objects.exists())

    def test_cuarto_no_admite_segunda_matricula_y_habilita_semestral_posterior(self):
        self.acreditar(3)
        cuarto, segundo = self.oferta(4), self.oferta(2)
        self.matricular(cuarto)
        with self.assertRaisesMessage(ValidationError, 'ya tiene una matrícula'):
            self.matricular(segundo)
        siguiente = self.oferta(4, mes=8)
        self.assertTrue(self.matricular(siguiente)[2])
        self.assertEqual(set(Matricula.objects.values_list('semestre_institucional', flat=True)),
                         {'2027-01', '2027-02'})

    def test_continuidad_incompleta_con_rechazo_y_autorizacion(self):
        faltante = next(m for m in self.materias if m.numero_ciclo_formativo == 3)
        self.acreditar(3, omitir=faltante)
        cuarto = self.oferta(4)
        with self.assertRaisesMessage(ValidationError, 'Dirección debe autorizar'):
            self.matricular(cuarto)
        negativa = antecedentes.decidir_continuidad(self.direccion, self.estudiante, cuarto, False,
            'Caso por revisar', revision=0, materias_revisadas=[faltante.pk])
        with self.assertRaisesMessage(ValidationError, 'Dirección debe autorizar'):
            self.matricular(cuarto)
        antecedentes.decidir_continuidad(self.direccion, self.estudiante, cuarto, True,
            'Continuidad documentada', revision=negativa.pk, materias_revisadas=[faltante.pk])
        self.assertTrue(self.matricular(cuarto)[2])
        self.assertNotIn(faltante.pk, antecedentes.materias_aprobadas(self.estudiante))

    def test_recuperacion_ordinaria_inscribe_solo_la_materia_pendiente(self):
        faltante = next(m for m in self.materias if m.numero_ciclo_formativo == 1)
        self.acreditar(1, omitir=faltante)
        fila = self.registrar(faltante, 'REPROBADA_ACADEMICAMENTE')
        antecedentes.resolver(self.direccion, fila, 1, 'VALIDADO', '')
        recuperacion = self.oferta(1)
        _, inscripciones, _ = self.matricular(recuperacion)
        self.assertEqual([fila.curso.materia_id for fila in inscripciones], [faltante.pk])

    def test_validacion_colectiva_excluye_y_reintenta(self):
        primera, segunda = [self.registrar(m) for m in self.materias[:2]]
        operacion = uuid4()
        with self.assertRaises(PermissionDenied):
            antecedentes.validar_colectivamente(self.secretaria, operacion, {primera.pk: 1}, 'Acta revisada')
        for _ in range(2):
            resultado = antecedentes.validar_colectivamente(self.direccion, operacion, {primera.pk: 1}, 'Acta revisada')
            self.assertEqual(resultado.cantidad, 1)
        segunda.refresh_from_db()
        self.assertEqual(segunda.estado, 'PENDIENTE')
        self.assertEqual(EventoAuditoria.objects.filter(correlacion=operacion, accion='Validado').count(), 1)

    def test_validacion_colectiva_obsoleta_revierte_todo(self):
        primera, segunda = [self.registrar(m) for m in self.materias[:2]]
        antecedentes.resolver(self.direccion, segunda, 1, 'RECHAZADO', 'Documento revisado')
        with self.assertRaisesMessage(ValidationError, 'antecedente cambió'):
            antecedentes.validar_colectivamente(self.direccion, uuid4(), {primera.pk: 1, segunda.pk: 1},
                                                'Las dos estaban pendientes')
        primera.refresh_from_db()
        self.assertEqual(primera.estado, 'PENDIENTE')

    def test_nuevo_ingreso_no_puede_alterar_el_post_a_ciclo_superior(self):
        segundo = self.oferta(2)
        self.client.force_login(self.secretaria)
        url = reverse('estudiante_matricular', args=[self.estudiante.pk])
        respuesta = self.client.post(url, {'ciclo': segundo.pk, 'fecha_matricula': segundo.fecha_inicio})
        self.assertContains(respuesta, 'La trayectoria habilita el ciclo 1')
        self.assertFalse(Matricula.objects.exists())
