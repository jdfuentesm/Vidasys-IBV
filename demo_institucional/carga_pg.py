"""Datos base PostgreSQL desde servicios de dominio, sin reloj de simulación."""

import secrets
from datetime import date

from academico import flujo
from academico.models import Estudiante
from core.models import Usuario

from .semilla import preparar_cursos, preparar_personal

_NOMBRES = ('Alba', 'Bruno', 'Celia', 'Darío', 'Elena', 'Fabián', 'Gala', 'Hugo', 'Iris', 'Joel',
            'Kiara', 'Leo', 'Mara', 'Nilo', 'Olga', 'Pablo', 'Rita', 'Saúl', 'Tania', 'Ulises')


class CargaInicial:
    inicio = date(2027, 1, 1)
    fin = date(2027, 6, 30)

    def __init__(self):
        self.usuarios = {}
        self.claves = {}

    def usuario(self, numero, rol):
        clave = secrets.token_urlsafe(24)
        cuenta = Usuario.objects.create_user(
            numero.lower(), f'{numero.lower()}@example.test', clave, rol=rol,
            debe_cambiar_password=True,
            is_staff=rol == 'ADMINISTRADOR', is_superuser=rol == 'ADMINISTRADOR',
        )
        self.claves[cuenta.numero_usuario] = clave
        return cuenta

    def cargar(self):
        preparar_personal(self)
        preparar_cursos(self)
        for indice in range(40):
            codigo = f'DEMO-2027-{indice + 1:03}'
            estudiante = Estudiante.objects.create(
                usuario=self.usuario(codigo, 'ESTUDIANTE'),
                codigo_estudiante=codigo, nombres=_NOMBRES[indice % 20],
                apellidos=('Amanecer (DEMO)' if indice < 20 else 'Horizonte (DEMO)'),
                correo=f'{codigo.lower()}@example.test', fecha_ingreso=self.inicio,
                estado='ACTIVO',
            )
            flujo.matricular(
                estudiante=estudiante, ciclo=self.ciclos[indice // 20],
                numero_matricula=f'DEMO-M{indice + 1:03}', fecha_matricula=self.inicio,
            )
