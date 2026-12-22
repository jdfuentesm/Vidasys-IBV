from datetime import date
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from core.models import EventoAuditoria, Usuario
from financiero import caja, saldos_iniciales
from financiero.consultas import cuenta, solvente
from financiero.models import ConceptoCobro, MovimientoCaja, Obligacion, Pago
from financiero.servicios import registrar_pago, reservar_recibo
from reportes.consultas import generar
from reportes.financiero_consultas import movimientos

from . import antecedentes, antecedentes_excel
from .models import AntecedenteAcademico, CicloAcademico, Estudiante, Materia


class ContinuidadInicialTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.secretaria = Usuario.objects.create_user('c8-secretaria', 'c8-secretaria@example.test', rol='SECRETARIA')
        cls.directora = Usuario.objects.create_user('c8-directora', 'c8-directora@example.test', rol='DIRECTORA')
        cls.admin = Usuario.objects.create_user('c8-admin', 'c8-admin@example.test', rol='ADMINISTRADOR')
        cls.docente = Usuario.objects.create_user('c8-docente', 'c8-docente@example.test', rol='MAESTRO')
        cls.estudiante = Estudiante.objects.create(codigo_estudiante='C8-E1', nombres='Persona',
            apellidos='Ficticia', fecha_ingreso=date(2027, 1, 4), estado='ACTIVO')
        cls.materia = Materia.objects.create(codigo_materia='C8-M1', nombre='Materia inicial de prueba',
                                            estado='ACTIVA', numero_ciclo_formativo=1)
        cls.ciclo = CicloAcademico.objects.create(nombre='Segundo ciclo de prueba', numero_ciclo=2,
            anio=2027, fecha_inicio=date(2027, 1, 4), fecha_fin=date(2027, 6, 4), estado='ACTIVO')
        cls.concepto = ConceptoCobro.objects.create(nombre='C8 concepto de prueba', estado='ACTIVO',
                                                     permite_abonos=True)

    def datos(self, **cambios):
        return dict(materia=self.materia, ciclo_original=1, periodo_original='2026-2', intento=1,
                    modalidad='RECONOCIDO', nota_final=None, resultado='APROBADA', referencia='ACTA FICTICIA',
                    motivo_reconocimiento='Certificación de prueba', observaciones='') | cambios

    def saldo(self, vencimiento=None, origen=date(2026, 10, 1)):
        return saldos_iniciales.registrar_saldo(self.secretaria, self.estudiante, dict(
            concepto=self.concepto, importe=Decimal('20.00'), descripcion='Saldo ficticio previo',
            periodo='2026-2', fecha_origen=origen, vencimiento_original=vencimiento,
            referencia='Recapitulación ficticia', observaciones='',
        ))

    def excel(self, *filas):
        libro = load_workbook(BytesIO(antecedentes_excel.plantilla()))
        for fila in filas:
            libro['Antecedentes'].append(fila)
        archivo = BytesIO()
        libro.save(archivo)
        archivo.seek(0)
        return archivo

    def fila(self, codigo=None, nota=None):
        return [codigo or self.estudiante.codigo_estudiante, self.materia.codigo_materia, 1,
                '2026-2', 1, 'RECONOCIDO', nota, 'APROBADA', 'Acta ficticia', 'Certificado', None]

    def test_reconocimiento_sin_nota_y_permisos(self):
        with self.assertRaises(PermissionDenied):
            antecedentes.registrar_antecedente(self.admin, self.estudiante, self.datos())
        registro = antecedentes.registrar_antecedente(self.secretaria, self.estudiante, self.datos())
        self.assertEqual(antecedentes.materias_aprobadas(self.estudiante), set())
        with self.assertRaises(PermissionDenied):
            antecedentes.resolver(self.admin, registro, 1, 'VALIDADO', '')
        antecedentes.resolver(self.directora, registro, 1, 'VALIDADO', '')
        with self.assertRaisesMessage(ValidationError, 'El antecedente cambió'):
            antecedentes.resolver(self.directora, registro, 1, 'RECHAZADO', 'Revisión tardía')
        registro.refresh_from_db()
        self.assertIsNone(registro.nota_final)
        self.assertEqual(antecedentes.materias_aprobadas(self.estudiante), {self.materia.pk})
        self.assertIn('Sin nota numérica', str(generar('calificaciones', self.directora, {'estudiante': self.estudiante})))
        self.client.force_login(self.docente)
        self.assertEqual(self.client.get(reverse('antecedentes_bandeja')).status_code, 403)

    def test_regla_historica_y_repeticion_sin_doble_aprobacion(self):
        datos = self.datos(modalidad='DETALLADO', nota_final=Decimal('65'), motivo_reconocimiento='')
        primero = antecedentes.registrar_antecedente(self.secretaria, self.estudiante, datos)
        self.assertTrue(primero.requiere_revision_historica)
        with self.assertRaisesMessage(ValidationError, 'fundamento'):
            antecedentes.resolver(self.directora, primero, 1, 'VALIDADO', '')
        antecedentes.resolver(self.directora, primero, 1, 'VALIDADO', 'Acta ficticia con umbral histórico.')
        segundo = antecedentes.registrar_antecedente(self.secretaria, self.estudiante, self.datos(intento=2))
        antecedentes.resolver(self.directora, segundo, 1, 'VALIDADO', '')
        self.assertEqual(len(antecedentes.validados(self.estudiante)), 2)
        self.assertEqual(antecedentes.promedio_historico_documentado(self.estudiante), Decimal(65))
        self.assertEqual(antecedentes.materias_aprobadas(self.estudiante), {self.materia.pk})

    def test_importacion_rechaza_formula_codigo_ambiguo_y_duplicado(self):
        with self.assertRaisesMessage(ValidationError, 'fórmulas'):
            antecedentes_excel.preparar(self.admin, self.excel(self.fila(nota='=1+1')))
        with self.assertRaisesMessage(ValidationError, 'desconocido'):
            antecedentes_excel.preparar(self.admin, self.excel(self.fila(codigo='DESCONOCIDO')))
        with self.assertRaisesMessage(ValidationError, 'repetido'):
            antecedentes_excel.preparar(self.admin, self.excel(self.fila(), self.fila()))
        self.assertFalse(AntecedenteAcademico.objects.exists())

    def test_confirmacion_importacion_atomica_reintentable(self):
        with self.assertRaises(PermissionDenied):
            antecedentes_excel.preparar(self.secretaria, self.excel(self.fila()))
        lote = antecedentes_excel.preparar(self.admin, self.excel(self.fila()))
        self.assertFalse(AntecedenteAcademico.objects.exists())
        self.assertEqual(antecedentes_excel.confirmar(self.admin, lote), 1)
        self.assertEqual(antecedentes_excel.confirmar(self.admin, lote), 1)
        self.assertEqual(AntecedenteAcademico.objects.get().estado, 'PENDIENTE')
        self.assertEqual(EventoAuditoria.objects.filter(accion='Importar').count(), 1)
        with self.assertRaises(ValidationError):
            antecedentes_excel.preparar(self.admin, self.excel(self.fila()))

    def test_continuidad_ambas_resoluciones_y_conservacion_de_la_materia(self):
        registro = antecedentes.registrar_antecedente(self.secretaria, self.estudiante, self.datos(
            modalidad='DETALLADO', resultado='REPROBADA_ACADEMICAMENTE',
            nota_final=Decimal('65'), motivo_reconocimiento='',
        ))
        antecedentes.resolver(self.directora, registro, 1, 'VALIDADO', '')
        hoy = date(2027, 1, 4)
        negativa = antecedentes.decidir_continuidad(self.directora, self.estudiante, self.ciclo, False,
                                                    'Falta revisión del período', revision=0, materias_revisadas=[self.materia.pk])
        with self.assertRaisesMessage(ValidationError, 'Dirección debe autorizar'):
            antecedentes.comprobar_continuidad(self.estudiante, self.ciclo, hoy)
        antecedentes.decidir_continuidad(self.directora, self.estudiante, self.ciclo, True,
                                         'Recuperación en oferta ordinaria', revision=negativa.pk,
                                         materias_revisadas=[self.materia.pk])
        antecedentes.comprobar_continuidad(self.estudiante, self.ciclo, hoy)
        self.assertEqual(list(antecedentes.pendientes_para(self.estudiante, self.ciclo, hoy)), [self.materia])
        self.assertEqual(antecedentes.materias_aprobadas(self.estudiante), set())

    def test_saldo_sin_vencimiento_cobrable_y_sin_bloqueo(self):
        saldo = self.saldo()
        self.assertEqual(cuenta(self.estudiante)['saldo_total'], 0)
        saldo = saldos_iniciales.resolver(self.directora, saldo, 1, 'VALIDADO')
        self.assertIsNone(saldo.obligacion.fecha_vencimiento)
        self.assertIsNone(saldo.obligacion.matricula_id)
        self.assertTrue(solvente(self.estudiante))
        self.assertEqual(cuenta(self.estudiante)['saldo_total'], Decimal('20.00'))
        self.assertFalse(Pago.objects.exists())
        self.assertFalse(MovimientoCaja.objects.exists())
        self.assertEqual(generar('saldos-iniciales', self.directora, {})['filas'][0][1], 'Saldo inicial')
        with self.assertRaises(ValidationError):
            saldos_iniciales.resolver(self.directora, saldo, 1, 'VALIDADO')
        self.assertEqual(Obligacion.objects.count(), 1)
        caja.abrir(usuario=self.secretaria, clave=uuid4(), fondo='0')
        pago, creado = registrar_pago(usuario=self.secretaria, estudiante=self.estudiante,
            token=reservar_recibo(self.secretaria, self.estudiante), metodo='EFECTIVO', referencia='',
            aplicaciones=[(saldo.obligacion_id, Decimal('20.00'))])
        self.assertTrue(creado)
        self.assertEqual(pago.monto_total, Decimal('20.00'))
        self.assertEqual(MovimientoCaja.objects.get().importe, Decimal('20.00'))
        self.assertEqual(cuenta(self.estudiante)['saldo_total'], 0)
        self.assertIn('Cobros de saldos iniciales', str(movimientos({})['filas']))

    def test_saldo_vencido_documentado_bloquea_canonico_sin_ingreso(self):
        saldo = saldos_iniciales.resolver(self.directora, self.saldo(date(2026, 10, 15), origen=None), 1, 'VALIDADO')
        self.assertIsNone(saldo.fecha_origen)
        self.assertEqual(saldo.obligacion.fecha_vencimiento, date(2026, 10, 15))
        self.assertFalse(solvente(self.estudiante))
        self.assertFalse(MovimientoCaja.objects.exists())

    def test_graduacion_exige_trayectoria_y_emite_un_solo_derecho(self):
        from academico.models import Curso, InscripcionCurso, Maestro, Matricula
        from financiero.graduacion import emitir, evaluar, tarifa_graduacion
        from financiero.models import ConceptoCobro, DerechoGraduacion, ReferenciaConcepto, Tarifa

        fecha = date(2027, 6, 4)
        curso_iv = CicloAcademico.objects.create(nombre='C8 cuarto ciclo', numero_ciclo=4, anio=2027,
            fecha_inicio=date(2027, 1, 4), fecha_fin=fecha, estado='ACTIVO')
        docente = Maestro.objects.create(usuario=self.docente, nombres='Docente', apellidos='Ficticio',
                                         pais='SV', estado='ACTIVO')
        matricula = Matricula.objects.create(estudiante=self.estudiante, ciclo=curso_iv,
            numero_matricula='C8-MAT-IV', estado='ACTIVA', fecha_matricula=curso_iv.fecha_inicio)
        for indice in range(6):
            materia = Materia.objects.create(codigo_materia=f'C8-IV-{indice}', nombre=f'C8 materia IV {indice}',
                                             estado='ACTIVA', numero_ciclo_formativo=4)
            curso = Curso.objects.create(ciclo=curso_iv, maestro=docente, materia=materia, modalidad='PRESENCIAL',
                                         estado='ACTIVO', fecha_inicio=curso_iv.fecha_inicio, fecha_fin=fecha)
            InscripcionCurso.objects.create(matricula=matricula, curso=curso, estado='APROBADA',
                                           fecha_inscripcion=curso_iv.fecha_inicio, fecha_cierre=fecha)
        Curso.objects.filter(ciclo=curso_iv).update(estado='FINALIZADO')
        historicos = []
        for numero in (1, 2, 3):
            for indice in range(6):
                materia = self.materia if numero == 1 and indice == 0 else Materia.objects.create(
                    codigo_materia=f'C8-{numero}-{indice}', nombre=f'C8 previa {numero} {indice}',
                    estado='ACTIVA', numero_ciclo_formativo=numero,
                )
                historicos.append(antecedentes.registrar_antecedente(
                    self.secretaria, self.estudiante, self.datos(materia=materia, ciclo_original=numero),
                ))
        for registro in historicos[:-2]:
            antecedentes.resolver(self.directora, registro, 1, 'VALIDADO', '')
        with self.assertRaisesMessage(ValidationError, 'Faltan materias aprobadas'):
            evaluar(matricula, fecha)
        for registro in historicos[-2:]:
            antecedentes.resolver(self.directora, registro, 1, 'VALIDADO', '')
        evaluar(matricula, fecha)
        inscripcion = matricula.inscripciones.order_by('pk').first()
        InscripcionCurso.objects.filter(pk=inscripcion.pk).update(estado='REPROBADA_ACADEMICAMENTE')
        with self.assertRaisesMessage(ValidationError, 'resultados cerrados'):
            evaluar(matricula, fecha)
        InscripcionCurso.objects.filter(pk=inscripcion.pk).update(estado='APROBADA')
        concepto = ConceptoCobro.objects.create(nombre='DERECHOS DE GRADUACIÓN', estado='ACTIVO')
        ReferenciaConcepto.objects.create(clave='GRADUACION', concepto=concepto)
        Tarifa.objects.create(concepto=concepto, importe=Decimal('50.00'), vigencia=date(2027, 1, 4),
                              responsable=self.directora, motivo='Tarifa de prueba')
        from unittest.mock import patch
        with patch('financiero.graduacion.fecha_local', return_value=fecha):
            tarifa = tarifa_graduacion(fecha)
            primero = emitir(self.directora, matricula, tarifa_revisada=tarifa.pk, fecha_revisada=fecha)
            segundo = emitir(self.directora, matricula, tarifa_revisada=tarifa.pk, fecha_revisada=fecha)
        self.assertTrue(primero[1])
        self.assertFalse(segundo[1])
        self.assertEqual(primero[0].pk, segundo[0].pk)
        self.assertEqual(DerechoGraduacion.objects.count(), 1)
        self.assertEqual(cuenta(self.estudiante)['saldo_total'], Decimal('50.00'))
