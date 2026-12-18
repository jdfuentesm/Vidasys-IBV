from datetime import date, time
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from core.ciclo_vida import aplicar
from core.models import EventoAuditoria, Usuario
from core.usuarios_servicios import cambiar_vinculo_docente
from . import test_flujo, planes
from .models import CicloAcademico, Curso, Estudiante, Maestro, Materia, Matricula, SesionClase


class AdministracionAcademicaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        base = test_flujo.FlujoAcademicoTests
        base.setUpTestData()
        cls.directora, cls.secretaria, cls.maestro = base.directora, base.secretaria, base.maestro
        cls.ciclo, cls.cursos, cls.estudiante = base.ciclo, base.cursos, base.estudiante
        cls.admin = Usuario.objects.create_user('f102c5-admin', 'admin@example.test', rol='ADMINISTRADOR')

    def test_alta_reintento_cambio_de_anio_y_reserva_historica(self):
        self.client.force_login(self.secretaria)
        url = reverse('estudiante_nuevo')
        Estudiante.objects.create(codigo_estudiante='IBV-2027-9999', nombres='Histórico',
                                  apellidos='Sintético', fecha_ingreso=date(2027, 1, 1), estado='ACTIVO')
        with patch('django.utils.timezone.localdate', return_value=date(2027, 1, 5)):
            datos = {'solicitud': str(uuid4()), 'nombres': 'Ana', 'apellidos': 'Ficticia',
                     'fecha_ingreso': '2027-01-05', 'codigo_estudiante': 'NO-ASIGNAR'}
            respuesta = self.client.post(url, datos)
            self.assertEqual(respuesta.status_code, 302)
            self.assertEqual(respuesta.url, self.client.post(url, datos).url)
            self.assertContains(self.client.get(respuesta.url), 'IBV-2027-10000')
        with patch('django.utils.timezone.localdate', return_value=date(2028, 1, 2)):
            respuesta = self.client.post(url, datos | {
                'solicitud': str(uuid4()), 'nombres': 'Luz', 'fecha_ingreso': '2028-01-02',
            }, follow=True)
            self.assertContains(respuesta, 'IBV-2028-0001')
        self.assertTrue(Estudiante.objects.filter(codigo_estudiante='IBV-2027-9999').exists())

    def test_matricula_web_asigna_referencia_y_conserva_codigo(self):
        self.client.force_login(self.secretaria)
        url = reverse('estudiante_matricular', args=[self.estudiante.pk])
        codigo = self.estudiante.codigo_estudiante
        datos = {'ciclo': self.ciclo.pk, 'fecha_matricula': '2026-01-02', 'numero_matricula': 'MANIPULADO'}
        for _ in range(2):
            vista = self.client.post(url, datos)
            self.assertContains(vista, codigo)
            self.assertNotContains(vista, 'MANIPULADO')
        matricula = Matricula.objects.get(estudiante=self.estudiante, ciclo=self.ciclo)
        self.assertTrue(matricula.numero_matricula.startswith('MAT-'))
        self.assertEqual(matricula.obligaciones.count(), 6)

    def test_materia_independiente_editable_y_con_dependencias_protegidas(self):
        url = reverse('catalogo_materias')
        datos = {'codigo_materia': 'NUEVA-05', 'nombre': 'Nueva materia'}
        self.client.force_login(self.directora)
        self.assertEqual(self.client.post(url, datos).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        materia = Materia.objects.get(codigo_materia='NUEVA-05')
        self.assertIsNone(materia.numero_ciclo_formativo)
        edicion = reverse('catalogo_materia_editar', args=[materia.pk])
        self.assertEqual(self.client.post(edicion, datos | {'nombre': 'Nombre actualizado'}).status_code, 302)
        self.assertContains(self.client.get(url, {'q': 'actualizado'}), 'Nombre actualizado')
        self.assertContains(self.client.post(url, datos | {'codigo_materia': 'nueva-05'}), 'ya está registrado')
        self.assertTrue(EventoAuditoria.objects.filter(entidad__iexact='materia', accion='Editar', registro=str(materia.pk)).exists())
        historica = self.cursos[0].materia
        aplicar(self.admin, 'materias', historica.pk, 'baja', 'Ensayo')
        with self.assertRaisesMessage(ValidationError, 'dependencias'):
            aplicar(self.admin, 'materias', historica.pk, 'eliminar', 'Ensayo')
        self.cursos[0].refresh_from_db()
        self.assertEqual(self.cursos[0].materia_id, historica.pk)

    def test_maestro_sin_cuenta_puede_programarse_y_avisa(self):
        self.client.force_login(self.admin)
        datos = {'nombres': 'Ada', 'apellidos': 'Ensayo', 'pais': 'SV'}
        respuesta = self.client.post(reverse('catalogo_maestros'), datos)
        maestro = Maestro.objects.get(nombres='Ada')
        self.assertEqual(respuesta.url, reverse('catalogo_maestro_editar', args=[maestro.pk]))
        self.assertEqual(self.client.post(respuesta.url, datos | {'pais': 'El Salvador'}).status_code, 302)
        plan = planes.abrir_periodo(actor=self.directora, ciclo=CicloAcademico(
            nombre='Nuevo período', numero_ciclo=2, anio=2027,
            fecha_inicio=date(2027, 1, 4), fecha_fin=date(2027, 6, 3)))
        filas = [{'maestro': maestro.pk, 'materia': curso.materia_id,
                  'modalidad': 'PRESENCIAL', 'horario': 'Lunes'} for curso in self.cursos]
        planes.guardar_borrador(actor=self.directora, ciclo_id=plan.ciclo_id, filas=filas, revision=1)
        planes.confirmar(actor=self.directora, ciclo_id=plan.ciclo_id, revision=2)
        self.client.force_login(self.directora)
        self.assertContains(self.client.get(reverse('plan_periodo', args=[plan.ciclo_id])), 'Cuenta docente pendiente')
        self.assertEqual(Curso.objects.filter(ciclo=plan.ciclo, maestro=maestro).count(), 6)
        self.assertEqual(Curso.objects.filter(ciclo=self.ciclo, maestro=self.maestro).count(), 6)

    def test_vinculo_controlado_y_revocacion_de_cursos(self):
        maestro = self.maestro
        anterior = maestro.usuario
        nueva = Usuario.objects.create_user('f102c5-nueva', 'nueva@example.test', rol='MAESTRO')
        self.client.force_login(self.admin)
        url = reverse('usuarios_vincular_maestro', args=[maestro.pk])
        datos = {'confirmar': 'on', 'motivo': 'Corrección ficticia'}
        self.assertContains(self.client.post(url, datos), 'El vínculo cambió')
        respuesta = self.client.post(url, datos | {'vinculo_previo': f'{maestro.pk}:{anterior.pk}'})
        self.assertEqual(respuesta.status_code, 302)
        self.client.force_login(anterior)
        self.assertEqual(self.client.get(reverse('registrar_calificacion'), {'curso': self.cursos[0].pk}).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {'confirmar': 'on', 'cuenta': nueva.pk}).status_code, 302)
        with self.assertRaisesMessage(ValidationError, 'otro vínculo'):
            cambiar_vinculo_docente(actor=self.admin, usuario_id=anterior.pk, maestro_id=maestro.pk)
        self.client.force_login(nueva)
        self.assertEqual(self.client.get(reverse('registrar_calificacion'), {'curso': self.cursos[0].pk}).status_code, 200)
        self.assertEqual(EventoAuditoria.objects.filter(entidad='Maestro', registro=str(maestro.pk)).count(), 2)

    def test_roles_institucionales_con_docencia_propia_y_sin_acceso_ajeno(self):
        from .solicitudes import decidir, solicitar

        pastor = Usuario.objects.create_user('f102c5-pastor', 'pastor@example.test', rol='PASTOR_PRINCIPAL')
        usuarios = (self.directora, pastor)
        docentes = []
        for usuario in usuarios:
            maestro = Maestro.objects.create(nombres='Docente', apellidos='Dual', pais='SV', estado='ACTIVO')
            cambiar_vinculo_docente(actor=self.admin, usuario_id=usuario.pk, maestro_id=maestro.pk)
            docentes.append(maestro)

        plan = planes.abrir_periodo(actor=self.directora, ciclo=CicloAcademico(
            nombre='Docencia dual', numero_ciclo=2, anio=2027,
            fecha_inicio=date(2027, 1, 4), fecha_fin=date(2027, 6, 3)))
        asignaciones = [*docentes, *([self.maestro] * 4)]
        filas = [{'maestro': maestro.pk, 'materia': curso.materia_id,
                  'modalidad': 'PRESENCIAL', 'horario': 'Lunes'}
                 for curso, maestro in zip(self.cursos, asignaciones)]
        planes.guardar_borrador(actor=self.directora, ciclo_id=plan.ciclo_id, filas=filas, revision=1)
        planes.confirmar(actor=self.directora, ciclo_id=plan.ciclo_id, revision=2)
        ajeno = self.cursos[-1].pk
        for usuario, maestro in zip(usuarios, docentes):
            propio = Curso.objects.get(ciclo=plan.ciclo, maestro=maestro)
            self.client.force_login(usuario)
            self.assertContains(self.client.get(reverse('mis_cursos')), propio.materia.nombre)
            self.assertEqual(self.client.get(reverse('registrar_calificacion'), {'curso': propio.pk}).status_code, 200)
            self.assertEqual(self.client.get(reverse('registrar_calificacion'), {'curso': ajeno}).status_code, 404)
            self.assertEqual(self.client.get(reverse('usuarios')).status_code, 403)
        self.assertEqual(self.client.get(reverse('reportes_consultar', args=['matriculas'])).status_code, 403)
        self.assertEqual(self.client.get(reverse('reportes_consultar', args=['calificaciones']),
                                         {'curso': ajeno}).status_code, 400)
        curso = Curso.objects.get(ciclo=plan.ciclo, maestro=docentes[0])
        sesion = SesionClase.objects.create(curso=curso, numero_clase=1, fecha=date(2027, 2, 1),
                                            hora_inicio=time(8), hora_fin=time(9), estado='PROGRAMADA')
        solicitud = solicitar(sesion_id=sesion.pk, usuario=self.directora, motivo='Ensayo', clave=uuid4())
        with self.assertRaisesMessage(ValidationError, 'no puede aprobar su propia solicitud'):
            decidir(solicitud_id=solicitud.pk, usuario=self.directora, decision='APROBADA')
        aplicar(self.admin, 'docentes', docentes[1].pk, 'baja', 'Ensayo')
        self.assertEqual(self.client.get(reverse('mis_cursos')).status_code, 403)
        self.client.force_login(self.directora)
        self.assertContains(self.client.get(reverse('configuracion_institucional')), 'Expediente inactivo')

    def test_identidad_y_estilo_compartidos_en_reportes_imprimibles(self):
        self.client.force_login(self.directora)
        for url in (reverse('reportes_consultar', args=['matriculas']),
                    reverse('finanzas_reporte', args=['resultados'])):
            vista = self.client.get(url, {'formato': 'imprimir'})
            self.assertContains(vista, 'reporte-identidad')
            self.assertContains(vista, '/static/img/logo.png')
            self.assertContains(vista, 'impresion_institucional.css')
            self.assertContains(vista, 'Generado el')
