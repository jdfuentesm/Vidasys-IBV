from datetime import date
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.test import TestCase
from django.urls import reverse

from academico.flujo import matricular
from academico.models import CicloAcademico, Estudiante, Matricula
from academico.test_flujo import FlujoAcademicoTests
from financiero.calendario import guardar, leer, legado_sintetico
from financiero.models import ConceptoCobro, ReferenciaConcepto, Tarifa
from .auditoria import registrar
from .ciclo_vida import aplicar
from .models import EventoAuditoria, Usuario


class ConsolidacionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        FlujoAcademicoTests.setUpTestData()
        cls.directora = FlujoAcademicoTests.directora
        cls.secretaria = FlujoAcademicoTests.secretaria
        cls.ciclo = FlujoAcademicoTests.ciclo
        cls.estudiante = FlujoAcademicoTests.estudiante
        cls.admin = Usuario.objects.create_user('control-f102c', 'control@example.test', rol='ADMINISTRADOR')
        for concepto in ConceptoCobro.objects.all():
            Tarifa.objects.create(concepto=concepto, vigencia=date(2026, 1, 2), importe=5 if concepto.nombre == "MATRICULA" else 10,
                                  responsable=cls.directora, motivo='Tarifa ficticia')

    def test_vista_previa_seis_obligaciones_y_permiso_dia(self):
        CicloAcademico.objects.filter(pk=self.ciclo.pk).update(fecha_inicio=date(2026, 1, 3), fecha_fin=date(2026, 6, 3))
        url = reverse('finanzas_calendario')
        datos = {'ciclo': self.ciclo.pk, 'anio': 2026, 'semestre': 1, 'dia_mensual': 12}
        self.client.force_login(self.secretaria)
        self.assertEqual(self.client.post(url, datos).status_code, 403)
        self.client.force_login(self.admin)
        vista = self.client.post(url, datos).context['form']
        self.assertEqual(vista.vista_previa[-1]['vencimiento'], date(2026, 5, 15))
        self.client.force_login(self.directora)
        vista = self.client.post(url, datos).context['form']
        self.assertEqual(vista.total, 55)
        self.assertEqual(len(vista.vista_previa), 6)
        self.assertEqual(vista.vista_previa[-1]['vencimiento'], date(2026, 5, 12))
        self.assertEqual(self.client.post(url, datos | {'firma': vista.firma}).status_code, 302)
        self.ciclo.refresh_from_db()
        self.assertEqual(leer(self.ciclo)['dia_mensual'], 12)

    def test_calendario_historico_conservado_y_bloquea_altas_nuevas(self):
        datos = leer(self.ciclo)
        guardar(self.ciclo, datos | {'version': 1, 'meses': datos['meses'][:5]})
        with legado_sintetico():
            anterior, _, _ = matricular(estudiante=self.estudiante, ciclo=self.ciclo,
                                        numero_matricula='PRUEBA-ANTERIOR', fecha_matricula=self.ciclo.fecha_inicio)
        obligaciones = list(anterior.obligaciones.values())
        estudiante = Estudiante.objects.create(
            nombres='Persona', apellidos='Ficticia', fecha_ingreso=date(2026, 1, 1), estado='ACTIVO',
        )
        with self.assertRaisesMessage(ValidationError, 'calendario histórico'):
            matricular(estudiante=estudiante, ciclo=self.ciclo, numero_matricula='PRUEBA-NUEVA',
                       fecha_matricula=self.ciclo.fecha_inicio)
        self.assertEqual(Matricula.objects.count(), 1)
        self.assertEqual(list(anterior.obligaciones.values()), obligaciones)

    def test_baja_reactivacion_eliminacion_y_ultimo_administrador(self):
        identificador = self.estudiante.pk
        aplicar(self.secretaria, 'estudiantes', identificador, 'baja', 'Ensayo')
        self.estudiante.refresh_from_db()
        self.assertEqual(self.estudiante.estado, 'INACTIVO')
        aplicar(self.secretaria, 'estudiantes', identificador, 'reactivar', 'Ensayo')
        with self.assertRaises(PermissionDenied):
            aplicar(self.secretaria, 'estudiantes', identificador, 'eliminar', 'Ensayo')
        with self.assertRaisesMessage(ValidationError, 'administrador activo'):
            aplicar(self.admin, 'cuentas', self.admin.pk, 'baja', 'Ensayo')
        aplicar(self.admin, 'estudiantes', identificador, 'eliminar', 'Registro ficticio erróneo')
        self.assertFalse(Estudiante.objects.filter(pk=identificador).exists())
        self.assertEqual(EventoAuditoria.objects.filter(registro=str(identificador), entidad__iexact='estudiante').count(), 3)

    def test_auditoria_filtra_datos_y_revierte_con_operacion(self):
        with transaction.atomic():
            registrar(self.admin, 'Prueba', 'Registrar', 'Ejemplo', 42,
                      despues={'estado': 'ACTIVO', 'password': 'valor reservado'})
            transaction.set_rollback(True)
        self.assertFalse(EventoAuditoria.objects.filter(modulo='Prueba').exists())
        evento = registrar(self.admin, 'Prueba', 'Registrar', 'Ejemplo', 42,
                           despues={'estado': 'ACTIVO', 'password': 'valor reservado'})
        self.assertEqual(evento.despues, {'estado': 'ACTIVO'})
        self.client.force_login(self.secretaria)
        self.assertEqual(self.client.get(reverse('auditoria_institucional')).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('auditoria_institucional'), {'formato': 'csv'}).status_code, 200)
