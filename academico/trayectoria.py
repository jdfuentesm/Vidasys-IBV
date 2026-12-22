"""Trayectoria institucional y elegibilidad de las ofertas ordinarias."""

from django.core.exceptions import ValidationError

from core.tiempo import fecha_local

from .antecedentes import aprobaciones_hasta, validados
from .models import CicloAcademico, DecisionContinuidad, InscripcionCurso, Materia, Matricula
from .semestres import clave


class Trayectoria:
    def __init__(self, estudiante, fecha=None):
        self.estudiante = estudiante
        self.fecha = fecha or fecha_local()
        self.aprobadas = aprobaciones_hasta(estudiante, self.fecha)
        self.catalogo = {n: set() for n, _ in Materia.CICLOS_FORMATIVOS}
        self.materias = Materia.objects.exclude(numero_ciclo_formativo__isnull=True).in_bulk()
        for m in self.materias.values():
            if m.numero_ciclo_formativo in self.catalogo:
                self.catalogo[m.numero_ciclo_formativo].add(m.pk)
        self.reprobadas = set()
        self.evidencia = set()
        self.historial = {n: set() for n in self.catalogo}
        historicas = validados(estudiante).values_list('ciclo_original', 'materia_id', 'resultado')
        vigentes = InscripcionCurso.objects.filter(
            matricula__estudiante=estudiante, matricula__estado='ACTIVA',
            curso__estado='FINALIZADO', fecha_cierre__lte=self.fecha,
        ).values_list('curso__ciclo__numero_ciclo', 'curso__materia_id', 'estado')
        for origen, filas in ((True, historicas), (False, vigentes)):
            for numero, materia, resultado in filas:
                if numero in self.catalogo:
                    self.evidencia.add(numero)
                    if origen:
                        self.historial[numero].add(materia)
                if resultado.startswith('REPROBADA') and materia not in self.aprobadas:
                    self.reprobadas.add(materia)
        self.decisiones = {}
        for decision in DecisionContinuidad.objects.filter(estudiante=estudiante).select_related('ciclo_destino'):
            self.decisiones.setdefault(decision.ciclo_destino_id, decision)
        self.matricula = Matricula.objects.filter(
            estudiante=estudiante, semestre_institucional=clave(self.fecha), estado='ACTIVA',
        ).select_related('ciclo').first()

    @property
    def configurado(self):
        return all(len(ids) == 6 for ids in self.catalogo.values())

    @property
    def ciclo_normal(self):
        return next((numero for numero, ids in self.catalogo.items() if not ids or ids - self.aprobadas), None)

    def alcance(self, numero):
        """Identifica los casos que Dirección puede resolver por oferta."""
        if not self.configurado or numero not in self.catalogo:
            return set()
        if numero > (self.ciclo_normal or 4) and numero == max(self.evidencia, default=0) + 1:
            return set().union(*(ids for n, ids in self.catalogo.items() if n < numero)) - self.aprobadas
        if numero < max(self.evidencia, default=0) and numero in self.evidencia:
            return self.catalogo[numero] - self.aprobadas
        return set()

    def autorizada(self, ciclo, pendientes):
        decision = self.decisiones.get(ciclo.pk)
        return bool(decision and decision.autorizada and pendientes and pendientes <= set(decision.materias_pendientes))

    def error(self, ciclo):
        if any(len(self.catalogo[n]) != 6 for n in self.catalogo if n < ciclo.numero_ciclo):
            return 'Revise la configuración de las seis materias oficiales de cada ciclo previo.'
        if self.ciclo_normal is None:
            return 'La trayectoria está completa. Dirección puede evaluar la graduación.'
        numero = ciclo.numero_ciclo
        if numero == self.ciclo_normal:
            if numero < max(self.evidencia, default=0):
                pendientes = self.alcance(numero)
                if not self.autorizada(ciclo, pendientes):
                    return 'Dirección debe autorizar la recuperación en la oferta ordinaria del ciclo de origen.'
            return ''
        pendientes = self.alcance(numero)
        if pendientes:
            if self.autorizada(ciclo, pendientes):
                return ''
            return 'Dirección debe autorizar la continuidad hacia este período con las materias pendientes vigentes.'
        return f'La trayectoria habilita el ciclo {self.ciclo_normal}. Revise los antecedentes antes de seleccionar un ciclo distinto.'

    def resumen(self):
        from financiero.graduacion import evaluar

        total = set().union(*self.catalogo.values())
        ultimo = max((n for n, ids in self.catalogo.items() if ids and ids <= self.aprobadas), default=None)
        activa = self.matricula.ciclo.numero_ciclo if self.matricula else None
        ofertas = list(CicloAcademico.objects.filter(
            estado='ACTIVO', fecha_fin__gte=self.fecha, plan__confirmado__isnull=False,
        ).order_by('fecha_inicio', 'pk'))
        vigentes = [c for c in ofertas if clave(c.fecha_inicio) == clave(self.fecha)]
        elegibles = [c for c in ofertas if clave(c.fecha_inicio) > clave(self.fecha)
                     or (not self.matricula and clave(c.fecha_inicio) == clave(self.fecha))]
        elegibles = [c for c in elegibles if not self.error(c)]
        inmediato = clave(elegibles[0].fecha_inicio) if elegibles else None
        habilitados = sorted({c.numero_ciclo for c in elegibles if clave(c.fecha_inicio) == inmediato})
        candidato = activa or (max(habilitados) if habilitados else self.ciclo_normal)
        incompletos = []
        ciclos = []
        for numero, nombre in Materia.CICLOS_FORMATIVOS:
            faltantes = self.catalogo[numero] - self.aprobadas
            if self.historial[numero]:
                incompletos.extend(self.materias[m] for m in sorted(faltantes - self.historial[numero]))
            autorizado = any(c.numero_ciclo == numero and self.autorizada(c, self.alcance(numero)) for c in vigentes)
            estado = ('Completado' if self.catalogo[numero] and not faltantes else
                      'En curso' if numero == activa and self.fecha <= self.matricula.ciclo.fecha_fin else
                      'Habilitado por Dirección' if autorizado else
                      'Con materias pendientes' if numero in self.evidencia and faltantes else 'Pendiente')
            clase = {'Completado': 'aprobada', 'En curso': 'bloqueada', 'Habilitado por Dirección': 'autorizada',
                     'Con materias pendientes': 'reprobada', 'Pendiente': 'pendiente'}[estado]
            ciclos.append({'nombre': nombre, 'numero': numero, 'estado': estado, 'clase': clase,
                           'total': len(self.catalogo[numero]), 'aprobadas': len(self.catalogo[numero] - faltantes),
                           'pendientes': [self.materias[m] for m in sorted(faltantes)]})
        graduacion = 'Pendiente de evaluación académica'
        ultima_iv = self.estudiante.matriculas.filter(ciclo__numero_ciclo=4, estado='ACTIVA',
            ciclo__fecha_fin__lte=self.fecha).select_related('ciclo', 'estudiante').order_by('-ciclo__fecha_fin').first()
        if ultima_iv:
            try:
                evaluar(ultima_iv, self.fecha)
            except ValidationError:
                graduacion = 'Aún no elegible'
            else:
                graduacion = 'Elegible académicamente'
        return {'ciclos': ciclos, 'ultimo': ultimo, 'siguiente': habilitados, 'actual': activa,
                'matricula': self.matricula, 'anio': (1 if candidato <= 2 else 2) if candidato else 2,
                'avance': round(100 * len(total & self.aprobadas) / len(total), 1) if total else 0,
                'aprobadas': len(total & self.aprobadas), 'reprobadas': len(total & self.reprobadas),
                'pendientes': len(total - self.aprobadas), 'incompletos': incompletos,
                'decisiones': list(self.decisiones.values()), 'graduacion': graduacion,
                'materias_reprobadas': [self.materias[m] for m in sorted(total & self.reprobadas)],
                'ciclo_normal': self.ciclo_normal}
