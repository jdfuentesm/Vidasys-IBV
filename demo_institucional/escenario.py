"""Escenario local de capacitación sobre los servicios de VidaSYS."""

import secrets
from datetime import date

from django.db import transaction

from academico.models import Estudiante
from core.models import Usuario
from financiero.calendario import legado_sintetico
from simulacion.generador import Escenario, generar_en_memoria, verificar_memoria

from .semilla import preparar_conceptos, preparar_cursos, preparar_materias, preparar_personal

REFERENCIA = date(2027, 3, 25)


class EscenarioInstitucional(Escenario):
    def __init__(self):
        super().__init__(2711, REFERENCIA)
        self.claves = {}

    def usuario(self, nombre, rol):
        clave = secrets.token_urlsafe(24)
        usuario = Usuario.objects.create_user(
            nombre.lower(), f'{nombre.lower()}@example.test', clave,
            rol=rol, debe_cambiar_password=False,
            is_staff=rol == 'ADMINISTRADOR', is_superuser=rol == 'ADMINISTRADOR',
        )
        self.claves[usuario.numero_usuario] = clave
        return usuario

    def preparar_personal(self):
        preparar_personal(self)
        self.secretaria = self.usuarios['SECRETARIA']
        self.directora = self.usuarios['DIRECTORA']
        self.admin = self.usuarios['ADMINISTRADOR']

    def preparar_cursos(self):
        preparar_cursos(self)

    def indice_nota(self, curso):
        return self.cursos.index(curso) + 1

    def tiene_nota_provisional(self, inscripcion):
        alumno = int(inscripcion.matricula.numero_matricula[-3:])
        return (alumno + self.indice_nota(inscripcion.curso)) % 3 == 0

    def crear_estudiante(self, indice, nombre, apellido):
        codigo = f'DEMO-2027-{indice + 1:03}'
        return Estudiante.objects.create(
            usuario=self.usuario(codigo, 'ESTUDIANTE'), codigo_estudiante=codigo,
            nombres=nombre, apellidos=f'{apellido} (DEMO)', correo=f'{codigo.lower()}@example.test',
            fecha_ingreso=self.inicio, estado='ACTIVO',
        )


def generar_demo_local():
    with legado_sintetico():
        return generar_en_memoria(EscenarioInstitucional())


def generar_demo_limpia():
    verificar_memoria()
    escenario = EscenarioInstitucional()
    with transaction.atomic():
        escenario.preparar_personal()
        materias = preparar_materias()
        conceptos = preparar_conceptos()
    escenario.resumen = {
        'cuentas_administrativas': len(escenario.claves) - len(escenario.maestros),
        'docentes': len(escenario.maestros),
        'materias': len(materias),
        'conceptos_cobro': len(conceptos),
    }
    return escenario
