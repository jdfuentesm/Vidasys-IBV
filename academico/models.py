from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from core.tiempo import ahora
from django.utils import timezone


class Estudiante(models.Model):
    id_estudiante = models.BigAutoField(primary_key=True)

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        db_column="id_usuario",
        null=True,
        blank=True,
        related_name="perfil_estudiante",
    )

    codigo_estudiante = models.CharField(max_length=30, unique=True)
    nombres = models.CharField(max_length=100)
    apellidos = models.CharField(max_length=100)
    fecha_nacimiento = models.DateField(null=True, blank=True)
    telefono = models.CharField(max_length=25, null=True, blank=True)
    correo = models.EmailField(max_length=150, null=True, blank=True)
    direccion = models.TextField(null=True, blank=True)
    fecha_ingreso = models.DateField()
    estado = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = "estudiante"
        verbose_name = "Estudiante"
        verbose_name_plural = "Estudiantes"

    def save(self, *args, **kwargs):
        if self._state.adding and not self.codigo_estudiante:
            from .identificacion import asignar_codigo
            with transaction.atomic():
                asignar_codigo(self)
                try:
                    return super().save(*args, **kwargs)
                except Exception:
                    self.codigo_estudiante = ''
                    raise
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.codigo_estudiante} - {self.nombres} {self.apellidos}"


class CorrelativoEstudiante(models.Model):
    anio = models.PositiveSmallIntegerField(primary_key=True)
    ultimo = models.PositiveBigIntegerField(default=0)


class SolicitudAltaEstudiante(models.Model):
    clave = models.UUIDField(primary_key=True)
    actor_id = models.PositiveBigIntegerField()
    estudiante = models.ForeignKey(Estudiante, null=True, on_delete=models.SET_NULL)


class FotoEstudiante(models.Model):
    estudiante = models.OneToOneField(Estudiante, on_delete=models.PROTECT, related_name='foto')
    contenido = models.BinaryField(editable=False)


class Maestro(models.Model):
    id_maestro = models.BigAutoField(primary_key=True)

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        db_column="id_usuario",
        null=True,
        blank=True,
        related_name="perfil_maestro",
    )

    nombres = models.CharField(max_length=100)
    apellidos = models.CharField(max_length=100)
    telefono = models.CharField(max_length=25, null=True, blank=True)
    correo = models.EmailField(max_length=150, null=True, blank=True)
    pais = models.CharField(max_length=80)
    estado = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = "maestro"
        verbose_name = "Maestro"
        verbose_name_plural = "Maestros"

    def __str__(self):
        return f"{self.nombres} {self.apellidos}"


class Materia(models.Model):
    CICLOS_FORMATIVOS = (
        (1, "Ciclo I"),
        (2, "Ciclo II"),
        (3, "Ciclo III"),
        (4, "Ciclo IV"),
    )

    id_materia = models.BigAutoField(primary_key=True)
    codigo_materia = models.CharField(max_length=30, unique=True)
    nombre = models.CharField(max_length=150)

    numero_ciclo_formativo = models.SmallIntegerField(
        choices=CICLOS_FORMATIVOS,
        verbose_name="Ciclo formativo histórico",
        null=True, blank=True, editable=False,
    )

    estado = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = "materia"
        verbose_name = "Materia"
        verbose_name_plural = "Materias"

    def __str__(self):
        return f"{self.codigo_materia} - {self.nombre}"


class CicloAcademico(models.Model):
    id_ciclo = models.BigAutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    numero_ciclo = models.SmallIntegerField()
    anio = models.SmallIntegerField()
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    estado = models.CharField(max_length=20)

    class Meta:
        managed = False
        db_table = "ciclo_academico"
        verbose_name = "Ciclo académico"
        verbose_name_plural = "Ciclos académicos"
        unique_together = (("numero_ciclo", "anio", "fecha_inicio"),)

    def __str__(self):
        return f"{self.nombre} - {self.anio}"


class PlanAcademico(models.Model):
    """Una oferta por ciclo/intervalo. Las filas de una oferta confirmada se materializan en Curso."""

    ciclo = models.OneToOneField(CicloAcademico, on_delete=models.PROTECT, related_name='plan')
    asignaciones = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=1)
    confirmado = models.DateTimeField(null=True, blank=True)
    modificado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                      related_name='planes_modificados')
    confirmado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                       null=True, related_name='planes_confirmados')


class Curso(models.Model):
    id_curso = models.BigAutoField(primary_key=True)

    ESTADOS_CURSO = (
        ("PROGRAMADO", "Programado"),
        ("ACTIVO", "Activo"),
        ("FINALIZADO", "Finalizado"),
        ("CANCELADO", "Cancelado"),
    )

    materia = models.ForeignKey(
        Materia,
        on_delete=models.PROTECT,
        db_column="id_materia",
        related_name="cursos",
    )

    maestro = models.ForeignKey(
        Maestro,
        on_delete=models.PROTECT,
        db_column="id_maestro",
        related_name="cursos",
    )

    ciclo = models.ForeignKey(
        CicloAcademico,
        on_delete=models.PROTECT,
        db_column="id_ciclo",
        related_name="cursos",
    )

    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    modalidad = models.CharField(max_length=20)
    horario = models.CharField(max_length=150, null=True, blank=True)
    estado = models.CharField(max_length=20, choices=ESTADOS_CURSO)

    def clean(self):
        super().clean()
        errores = {}

        ciclo = None

        if self.__dict__.get("ciclo_id") is not None:
            ciclo = self.ciclo

        plan = PlanAcademico.objects.filter(ciclo_id=ciclo.pk).first() if ciclo and ciclo.pk else None
        asignada = plan and any(
            fila['materia'] == self.materia_id and fila['maestro'] == self.maestro_id
            for fila in plan.asignaciones
        )
        if plan and not asignada:
            errores['materia'] = 'El curso debe coincidir con una asignación de la programación.'

        # La fecha final no puede ser anterior a la inicial.
        if (
            self.fecha_inicio is not None
            and self.fecha_fin is not None
            and self.fecha_fin < self.fecha_inicio
        ):
            errores["fecha_fin"] = (
                "La fecha final del curso no puede ser anterior a la fecha inicial."
            )

        # Las fechas del curso deben estar dentro del ciclo académico.
        if (
            ciclo is not None
            and self.fecha_inicio is not None
            and not ciclo.fecha_inicio <= self.fecha_inicio <= ciclo.fecha_fin
        ):
            errores["fecha_inicio"] = (
                "La fecha inicial del curso debe estar dentro "
                "del período del ciclo académico."
            )

        if (
            ciclo is not None
            and self.fecha_fin is not None
            and not ciclo.fecha_inicio <= self.fecha_fin <= ciclo.fecha_fin
        ):
            errores["fecha_fin"] = (
                "La fecha final del curso debe estar dentro "
                "del período del ciclo académico."
            )

        # Para finalizar un curso deben haberse realizado entre 5 y 8 clases.
        if self.estado == "FINALIZADO":
            if self.pk is None:
                errores["estado"] = (
                    "Primero debe guardar el curso antes de poder finalizarlo."
                )
            else:
                sesiones_curso = SesionClase.objects.filter(curso_id=self.pk)

                cantidad_impartidas = sesiones_curso.filter(estado="IMPARTIDA").count()

                cantidad_pendientes = sesiones_curso.filter(
                    estado__in=("PROGRAMADA", "SUSPENDIDA")
                ).count()

                if cantidad_impartidas < 5:
                    errores["estado"] = (
                        "El curso no puede finalizar porque debe tener "
                        "al menos 5 clases impartidas."
                    )
                elif cantidad_impartidas > 8:
                    errores["estado"] = (
                        "El curso no puede tener más de 8 clases impartidas."
                    )

                if cantidad_pendientes > 0:
                    errores["estado"] = (
                        errores.get("estado", "")
                        + " No deben quedar sesiones programadas o suspendidas "
                        "al finalizar el curso."
                    ).strip()

        if self.pk and (anterior := Curso.objects.filter(pk=self.pk).first()):
            campos = ('materia_id', 'maestro_id', 'ciclo_id', 'fecha_inicio', 'fecha_fin', 'modalidad', 'horario')
            if any(getattr(self, campo) != getattr(anterior, campo) for campo in campos):
                if anterior.distribucion_bloqueada():
                    errores['__all__'] = 'La programación del curso ya tiene historial o está confirmada.'

        if errores:
            raise ValidationError(errores)

    def distribucion_bloqueada(self):
        return (self.inscripciones.exists() or self.sesiones.exclude(estado='PROGRAMADA').exists()
                or PlanAcademico.objects.filter(ciclo_id=self.ciclo_id, confirmado__isnull=False).exists())

    def delete(self, *args, **kwargs):
        with transaction.atomic():
            curso = Curso.objects.select_for_update().filter(pk=self.pk).first() if self.pk else None
            if curso and (curso.distribucion_bloqueada() or curso.sesiones.exists()):
                raise ValidationError('La programación del curso ya tiene historial o está confirmada.')
            return super().delete(*args, **kwargs)

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.pk:
                Curso.objects.select_for_update().filter(pk=self.pk).exists()
            self.full_clean()
            return super().save(*args, **kwargs)

    class Meta:
        managed = False
        db_table = "curso"
        verbose_name = "Curso"
        verbose_name_plural = "Cursos"
        unique_together = (("materia", "ciclo"),)

    def __str__(self):
        return f"{self.materia.nombre} - {self.ciclo}"


class Matricula(models.Model):
    id_matricula = models.BigAutoField(primary_key=True)

    estudiante = models.ForeignKey(
        Estudiante,
        on_delete=models.PROTECT,
        db_column="id_estudiante",
        related_name="matriculas",
    )

    ciclo = models.ForeignKey(
        CicloAcademico,
        on_delete=models.PROTECT,
        db_column="id_ciclo",
        related_name="matriculas",
    )

    numero_matricula = models.CharField(max_length=30, unique=True)
    fecha_matricula = models.DateField()
    semestre_institucional = models.CharField(max_length=7, editable=False)
    estado = models.CharField(max_length=20)
    observaciones = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "matricula"

        constraints = (
            models.UniqueConstraint(
                fields=['estudiante', 'semestre_institucional'], condition=models.Q(estado='ACTIVA'),
                name='uq_matricula_ordinaria_semestre',
            ),
            models.UniqueConstraint(
                fields=["estudiante", "ciclo"],
                name="uq_matricula_estudiante_ciclo",
            ),
        )

        verbose_name = "Matrícula"
        verbose_name_plural = "Matrículas"

    def save(self, *args, **kwargs):
        from .semestres import clave

        if self.ciclo_id is not None and not self.semestre_institucional:
            self.semestre_institucional = clave(self.ciclo.fecha_inicio)
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.numero_matricula


class InscripcionCurso(models.Model):
    id_inscripcion = models.BigAutoField(primary_key=True)

    matricula = models.ForeignKey(
        Matricula,
        on_delete=models.PROTECT,
        db_column="id_matricula",
        related_name="inscripciones",
    )

    curso = models.ForeignKey(
        Curso,
        on_delete=models.PROTECT,
        db_column="id_curso",
        related_name="inscripciones",
    )

    fecha_inscripcion = models.DateField()
    estado = models.CharField(max_length=40)
    fecha_cierre = models.DateField(null=True, blank=True)
    motivo_cierre = models.TextField(null=True, blank=True)
    observaciones = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "inscripcion_curso"

        constraints = (
            models.UniqueConstraint(
                fields=["matricula", "curso"],
                name="uq_inscripcion_matricula_curso",
            ),
        )

        verbose_name = "Inscripción en curso"
        verbose_name_plural = "Inscripciones en cursos"

    def __str__(self):
        return f"{self.matricula} - {self.curso}"


class SesionClase(models.Model):
    NUMEROS_CLASE = (
        (1, "Clase 1"),
        (2, "Clase 2"),
        (3, "Clase 3"),
        (4, "Clase 4"),
        (5, "Clase 5"),
        (6, "Clase 6"),
        (7, "Clase 7 extraordinaria"),
        (8, "Clase 8 extraordinaria"),
    )

    id_sesion = models.BigAutoField(primary_key=True)

    curso = models.ForeignKey(
        Curso,
        on_delete=models.PROTECT,
        db_column="id_curso",
        related_name="sesiones",
    )

    numero_clase = models.SmallIntegerField(
        choices=NUMEROS_CLASE,
        verbose_name="Número de clase",
    )

    ESTADOS_SESION = (
        ("PROGRAMADA", "Programada"),
        ("IMPARTIDA", "Impartida"),
        ("SUSPENDIDA", "Suspendida"),
        ("CANCELADA", "Cancelada"),
    )

    fecha = models.DateField()
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    estado = models.CharField(max_length=20, choices=ESTADOS_SESION)
    es_extraordinaria = models.BooleanField(
        default=False,
        verbose_name="¿Es extraordinaria?",
    )

    motivo_extension = models.TextField(
        null=True,
        blank=True,
        verbose_name="Motivo de la extensión",
    )

    usuario_autoriza = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        db_column="id_usuario_autoriza",
        null=True,
        blank=True,
        related_name="sesiones_extraordinarias_autorizadas",
        verbose_name="Directora que autoriza",
    )

    fecha_autorizacion = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Fecha de autorización",
    )

    observaciones = models.TextField(null=True, blank=True)

    def clean(self):
        super().clean()
        errores = {}

        if self.numero_clase is not None:
            if not 1 <= self.numero_clase <= 8:
                errores["numero_clase"] = "El número de clase debe estar entre 1 y 8."

            elif self.numero_clase <= 6:
                self.es_extraordinaria = False

            else:
                self.es_extraordinaria = True

                if not self.motivo_extension or not self.motivo_extension.strip():
                    errores["motivo_extension"] = (
                        "Debe indicar el motivo de la clase extraordinaria."
                    )

                usuario = self.usuario_autoriza
                if usuario is None:
                    errores.setdefault("__all__", []).append(
                        "La clase extraordinaria debe ser autorizada por la directora."
                    )
                elif usuario.rol != "DIRECTORA":
                    errores.setdefault("__all__", []).append(
                        "Solamente una usuaria con rol DIRECTORA "
                        "puede autorizar esta clase."
                    )

                if self.fecha_autorizacion is None:
                    errores.setdefault("__all__", []).append(
                        "Debe registrar la fecha de autorización."
                    )

        if (
            self.hora_inicio is not None
            and self.hora_fin is not None
            and self.hora_fin <= self.hora_inicio
        ):
            errores["hora_fin"] = "La hora final debe ser posterior a la hora inicial."

        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    class Meta:
        managed = False
        db_table = "sesion_clase"

        constraints = (
            models.UniqueConstraint(
                fields=["curso", "numero_clase"],
                name="uq_sesion_curso_numero_clase",
            ),
        )

        verbose_name = "Sesión de clase"
        verbose_name_plural = "Sesiones de clase"

    def __str__(self):
        tipo = " extraordinaria" if self.es_extraordinaria else ""
        return f"{self.curso} - Clase {self.numero_clase}{tipo}"


class Asistencia(models.Model):
    id_asistencia = models.BigAutoField(primary_key=True)

    ESTADOS_ASISTENCIA = (
        ("PRESENTE", "Presente"),
        ("AUSENTE_JUSTIFICADA", "Ausencia justificada"),
        ("AUSENTE_INJUSTIFICADA", "Ausencia injustificada"),
    )

    inscripcion = models.ForeignKey(
        InscripcionCurso,
        on_delete=models.PROTECT,
        db_column="id_inscripcion",
        related_name="asistencias",
    )

    sesion = models.ForeignKey(
        SesionClase,
        on_delete=models.PROTECT,
        db_column="id_sesion",
        related_name="asistencias",
    )

    estado_asistencia = models.CharField(max_length=30, choices=ESTADOS_ASISTENCIA)
    observaciones = models.TextField(null=True, blank=True)

    def clean(self):
        from .asistencia import motivo_bloqueo

        super().clean()
        errores = {}
        if self.estado_asistencia not in dict(self.ESTADOS_ASISTENCIA):
            errores["estado_asistencia"] = "Seleccione un estado de asistencia válido."
        if self.inscripcion_id is not None and self.sesion_id is not None:
            try:
                motivo = motivo_bloqueo(self.inscripcion, self.sesion)
            except (InscripcionCurso.DoesNotExist, SesionClase.DoesNotExist):
                motivo = "La inscripción o sesión seleccionada ya no existe."
            if motivo:
                errores["__all__"] = motivo
        if self.pk:
            anterior = Asistencia.objects.using(self._state.db or "default").filter(pk=self.pk).values(
                "inscripcion_id", "sesion_id"
            ).first()
            if anterior and (anterior["inscripcion_id"] != self.inscripcion_id or anterior["sesion_id"] != self.sesion_id):
                errores["__all__"] = "No se puede trasladar una asistencia a otra inscripción o sesión."
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        database = kwargs.get("using") or self._state.db or "default"
        with transaction.atomic(using=database):
            # Mismo orden que el registro masivo: curso, sesión, matrículas, inscripciones.
            sesion_previa = SesionClase.objects.using(database).get(pk=self.sesion_id)
            curso = Curso.objects.using(database).select_for_update().get(pk=sesion_previa.curso_id)
            if curso.estado in ("FINALIZADO", "CANCELADO"):
                raise ValidationError("Curso finalizado o cancelado: asistencia solo para consulta.")
            sesion = SesionClase.objects.using(database).select_for_update().get(pk=self.sesion_id)
            inscripcion_previa = InscripcionCurso.objects.using(database).get(pk=self.inscripcion_id)
            matricula = Matricula.objects.using(database).select_for_update().get(pk=inscripcion_previa.matricula_id)
            inscripcion = InscripcionCurso.objects.using(database).select_for_update().get(pk=self.inscripcion_id)
            if sesion.curso_id != curso.pk or inscripcion.matricula_id != matricula.pk:
                raise ValidationError("Las relaciones cambiaron. Recargue la asistencia antes de guardar.")
            sesion.curso = curso
            inscripcion.matricula = matricula
            if inscripcion.curso_id == curso.pk:
                inscripcion.curso = curso
            self.inscripcion = inscripcion
            self.sesion = sesion
            self.full_clean()
            super().save(*args, **kwargs)
            if self.estado_asistencia == "AUSENTE_INJUSTIFICADA":
                cantidad = Asistencia.objects.using(database).filter(
                    inscripcion_id=inscripcion.pk, estado_asistencia="AUSENTE_INJUSTIFICADA"
                ).count()
                if cantidad >= 2:
                    if inscripcion.fecha_cierre is not None or inscripcion.motivo_cierre:
                        raise ValidationError("Existe un cierre previo. Se requiere revisión de Dirección; no se modificó la asistencia.")
                    InscripcionCurso.objects.using(database).filter(pk=inscripcion.pk, estado="CURSANDO").update(
                        estado="REPROBADA_POR_INASISTENCIA", fecha_cierre=sesion.fecha,
                        motivo_cierre="Acumuló dos ausencias injustificadas.",
                    )

    class Meta:
        managed = False
        db_table = "asistencia"

        constraints = (
            models.UniqueConstraint(
                fields=["inscripcion", "sesion"],
                name="uq_asistencia_inscripcion_sesion",
            ),
        )

        verbose_name = "Asistencia"
        verbose_name_plural = "Asistencias"

    def __str__(self):
        return (
            f"{self.inscripcion} - "
            f"Clase {self.sesion.numero_clase}: "
            f"{self.estado_asistencia}"
        )


class Calificacion(models.Model):
    id_calificacion = models.BigAutoField(primary_key=True)

    ESTADOS_CALIFICACION = (
        ("PENDIENTE", "Pendiente"),
        ("APROBADA", "Aprobada"),
        ("REPROBADA_ACADEMICAMENTE", "Reprobada académicamente"),
    )

    inscripcion = models.OneToOneField(
        InscripcionCurso,
        on_delete=models.PROTECT,
        db_column="id_inscripcion",
        related_name="calificacion",
    )

    nota_final = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
    )

    fecha_registro = models.DateTimeField(null=True, blank=True)
    estado = models.CharField(max_length=30, choices=ESTADOS_CALIFICACION)
    observaciones = models.TextField(null=True, blank=True)
    # --- CAMPOS DE APRECIACIÓN (Máximo 100 puntos) ---
    nota_asistencia = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Asistencia (40)",
    )
    nota_uniforme = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Uniforme (20)",
    )
    nota_participacion = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Participación (20)",
    )
    nota_companerismo = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Compañerismo (20)",
    )
    puntos_extras = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Puntos Extras (Máx 10)",
    )

    # --- CAMPOS DE TAREAS Y EXÁMENES ---
    tarea_1 = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    examen_1 = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    tarea_2 = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    examen_2 = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )

    # Límites existentes de apreciación y rangos de evaluación confirmados por el usuario.
    LIMITES_COMPONENTES = {
        "nota_asistencia": Decimal("40"),
        "nota_uniforme": Decimal("20"),
        "nota_participacion": Decimal("20"),
        "nota_companerismo": Decimal("20"),
        "puntos_extras": Decimal("10"),
        "tarea_1": Decimal("100"),
        "examen_1": Decimal("100"),
        "tarea_2": Decimal("100"),
        "examen_2": Decimal("100"),
    }
    COMPONENTES = tuple(LIMITES_COMPONENTES)

    def clean(self):
        super().clean()
        errores = {}
        for campo in self.COMPONENTES:
            valor = getattr(self, campo)
            if valor is None or not isinstance(valor, Decimal) or not valor.is_finite():
                errores[campo] = "Ingrese una nota numérica válida."
            elif valor < 0:
                errores[campo] = "La nota no puede ser negativa."
            elif valor > self.LIMITES_COMPONENTES[campo]:
                errores[campo] = f"La nota no puede superar {self.LIMITES_COMPONENTES[campo]}."

        if self.inscripcion_id is not None and self.inscripcion.estado == "REPROBADA_POR_INASISTENCIA":
            errores["__all__"] = "No se pueden registrar notas: la inscripción está reprobada por inasistencia."
        if errores:
            raise ValidationError(errores)

    def calcular_nota(self):
        """Conserva la fórmula de 8e668f5; cero es una nota según la regla confirmada."""
        apreciacion = min(
            sum((getattr(self, campo) for campo in self.COMPONENTES[:5]), Decimal("0")),
            Decimal("100"),
        )
        evaluaciones = sum(
            (getattr(self, campo) for campo in ("tarea_1", "examen_1", "tarea_2", "examen_2")),
            Decimal("0"),
        )
        return (min((apreciacion + evaluaciones) / Decimal("5"), Decimal("100"))
                .quantize(Decimal("0.01")))

    @staticmethod
    def estado_para_nota(nota):
        return ("PENDIENTE" if nota is None else
                "APROBADA" if nota >= 70 else "REPROBADA_ACADEMICAMENTE")

    def save(self, *args, **kwargs):
        database = kwargs.get("using") or self._state.db or "default"
        with transaction.atomic(using=database):
            previa = InscripcionCurso.objects.using(database).get(pk=self.inscripcion_id)
            curso = Curso.objects.using(database).select_for_update().get(pk=previa.curso_id)
            inscripcion = InscripcionCurso.objects.using(database).select_for_update().get(pk=self.inscripcion_id)
            if curso.estado != "ACTIVO":
                raise ValidationError("Las calificaciones solo se modifican en un curso activo. No existe reapertura automática.")
            if inscripcion.estado != "CURSANDO" or inscripcion.matricula.estado != "ACTIVA":
                raise ValidationError("Inscripción cerrada o matrícula no activa. Solicite revisión de Dirección.")
            self.inscripcion = inscripcion
            self.full_clean(exclude=["nota_final", "estado", "fecha_registro"])
            self.nota_final = self.calcular_nota()
            self.estado = "PENDIENTE"
            if self.fecha_registro is None:
                self.fecha_registro = ahora()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = set(kwargs["update_fields"]) | set(self.COMPONENTES) | {
                    "nota_final", "estado", "fecha_registro",
                }
            super().save(*args, **kwargs)

    class Meta:
        managed = False
        db_table = "calificacion"
        verbose_name = "Calificación"
        verbose_name_plural = "Calificaciones"

    def __str__(self):
        nota = self.nota_final if self.nota_final is not None else "Pendiente"
        return f"{self.inscripcion} - Nota: {nota}"


class SolicitudAcademica(models.Model):
    """Historial de cancelaciones; las decisiones solo se escriben desde el servicio."""
    TIPOS = [("CANCELACION_SESION", "Cancelación de sesión"), ("CORRECCION_CALIFICACION", "Corrección de calificación")]
    tipo = models.CharField(max_length=30, choices=TIPOS, default="CANCELACION_SESION")
    inscripcion = models.ForeignKey(InscripcionCurso, null=True, blank=True, on_delete=models.PROTECT)
    clave = models.UUIDField(unique=True, editable=False)
    curso = models.ForeignKey(Curso, on_delete=models.PROTECT)
    sesion = models.ForeignKey(SesionClase, null=True, blank=True, on_delete=models.PROTECT)
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="solicitudes_academicas")
    motivo = models.TextField()
    estado = models.CharField(max_length=12, default="PENDIENTE", choices=[(s, s.title()) for s in ("PENDIENTE", "APROBADA", "RECHAZADA")])
    directora = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="decisiones_academicas")
    motivo_decision = models.TextField(blank=True)
    fecha_solicitud = models.DateTimeField(default=ahora, editable=False)
    fecha_decision = models.DateTimeField(null=True, blank=True)
    anteriores = models.JSONField()
    propuestos = models.JSONField(default=dict)
    aplicados = models.JSONField(default=dict)

    def save(self, *args, **kwargs):
        if self.pk:
            anterior = type(self).objects.get(pk=self.pk)
            if anterior.estado != "PENDIENTE":
                raise ValidationError("Las resoluciones académicas son inmutables.")
            campos = ("tipo", "inscripcion_id", "clave", "curso_id", "sesion_id", "solicitante_id", "motivo",
                      "fecha_solicitud", "anteriores", "propuestos")
            if any(getattr(self, campo) != getattr(anterior, campo) for campo in campos):
                raise ValidationError("No se puede modificar una solicitud presentada.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Las solicitudes se conservan como historial académico.")

    class Meta:
        db_table = "solicitud_academica"
        ordering = ["-fecha_solicitud", "-pk"]
        indexes = [models.Index(fields=["estado", "fecha_solicitud"], name="sol_acad_bandeja")]
        constraints = [
            models.CheckConstraint(condition=(
                models.Q(tipo="CANCELACION_SESION", sesion__isnull=False, inscripcion__isnull=True) |
                models.Q(tipo="CORRECCION_CALIFICACION", sesion__isnull=True, inscripcion__isnull=False)
            ), name="sol_acad_destino_por_tipo"),
            models.UniqueConstraint(fields=["inscripcion"], condition=models.Q(estado="PENDIENTE", tipo="CORRECCION_CALIFICACION"), name="sol_acad_nota_pendiente"),
            models.CheckConstraint(condition=(
            models.Q(estado="PENDIENTE", directora__isnull=True, fecha_decision__isnull=True) |
            models.Q(estado__in=["APROBADA", "RECHAZADA"], directora__isnull=False, fecha_decision__isnull=False)
        ), name="sol_acad_decision_coherente"),
            models.UniqueConstraint(fields=["sesion"], condition=models.Q(estado="PENDIENTE"), name="sol_acad_unica_pendiente"),
            models.CheckConstraint(condition=(~models.Q(estado="RECHAZADA") | models.Q(motivo_decision__regex=r"\S")), name="sol_acad_rechazo_motivado"),
        ]


class CorrelativoMatricula(models.Model):
    periodo = models.CharField(max_length=7, primary_key=True)
    ultimo = models.PositiveBigIntegerField(default=0)


class AntecedenteAcademico(models.Model):
    class Modalidad(models.TextChoices):
        DETALLADO = 'DETALLADO', 'Historial detallado'
        RECONOCIDO = 'RECONOCIDO', 'Reconocimiento certificado'

    class Resultado(models.TextChoices):
        APROBADA = 'APROBADA', 'Aprobada'
        REPROBADA_ACADEMICAMENTE = 'REPROBADA_ACADEMICAMENTE', 'Reprobada académicamente'
        REPROBADA_POR_INASISTENCIA = 'REPROBADA_POR_INASISTENCIA', 'Reprobada por inasistencia'
        PENDIENTE = 'PENDIENTE', 'Pendiente'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente de validación'
        VALIDADO = 'VALIDADO', 'Validado'
        RECHAZADO = 'RECHAZADO', 'Rechazado'
        CORREGIR = 'CORREGIR', 'Requiere corrección'

    estudiante = models.ForeignKey(Estudiante, on_delete=models.PROTECT, related_name='antecedentes')
    lote_importacion = models.ForeignKey('LoteAntecedentes', on_delete=models.PROTECT,
                                       null=True, blank=True, related_name='antecedentes')
    materia = models.ForeignKey(Materia, on_delete=models.PROTECT)
    ciclo_original = models.SmallIntegerField(choices=Materia.CICLOS_FORMATIVOS)
    periodo_original = models.CharField(max_length=100)
    intento = models.PositiveSmallIntegerField(default=1)
    modalidad = models.CharField(max_length=12, choices=Modalidad)
    nota_final = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    resultado = models.CharField(max_length=30, choices=Resultado)
    referencia = models.CharField(max_length=200)
    motivo_reconocimiento = models.CharField(max_length=300, blank=True)
    observaciones = models.CharField(max_length=500, blank=True)
    estado = models.CharField(max_length=10, choices=Estado, default=Estado.PENDIENTE)
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                      related_name='antecedentes_registrados')
    registrado_el = models.DateTimeField()
    revisado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name='antecedentes_revisados', null=True, blank=True)
    revisado_el = models.DateTimeField(null=True, blank=True)
    motivo_revision = models.CharField(max_length=300, blank=True)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                models.F('estudiante'), models.F('materia'), models.F('ciclo_original'),
                models.functions.Lower('periodo_original'), models.F('intento'),
                name='academico_antecedente_intento_unico',
            ),
            models.CheckConstraint(condition=models.Q(intento__gte=1), name='antecedente_intento_positivo'),
            models.CheckConstraint(
                condition=models.Q(nota_final__isnull=True) | models.Q(nota_final__range=(0, 100)),
                name='antecedente_nota_en_rango',
            ),
            models.CheckConstraint(
                condition=~models.Q(modalidad='RECONOCIDO')
                | models.Q(resultado='APROBADA', nota_final__isnull=True),
                name='antecedente_reconocido_sin_nota',
            ),
        ]

    def clean(self):
        super().clean()
        self.periodo_original = ' '.join(self.periodo_original.split())
        self.referencia = self.referencia.strip()
        self.motivo_reconocimiento = self.motivo_reconocimiento.strip()
        if not self.periodo_original or not self.referencia:
            raise ValidationError('Indique el período original y el respaldo documental.')
        if self.modalidad == self.Modalidad.RECONOCIDO:
            if self.resultado != self.Resultado.APROBADA or self.nota_final is not None:
                raise ValidationError('El reconocimiento certifica una aprobación sin nota.')
            if not self.motivo_reconocimiento:
                raise ValidationError('Indique el motivo del reconocimiento.')
        elif self.nota_final is None and self.resultado in (
            self.Resultado.APROBADA, self.Resultado.REPROBADA_ACADEMICAMENTE
        ):
            raise ValidationError('El historial detallado requiere la nota final documentada.')

    @property
    def requiere_revision_historica(self):
        return (
            self.modalidad == self.Modalidad.DETALLADO
            and self.nota_final is not None
            and self.resultado in (self.Resultado.APROBADA, self.Resultado.REPROBADA_ACADEMICAMENTE)
            and Calificacion.estado_para_nota(self.nota_final) != self.resultado
        )

    @property
    def resultado_visible(self):
        if self.modalidad == self.Modalidad.RECONOCIDO:
            return 'Aprobada por reconocimiento histórico'
        return self.get_resultado_display()


class DecisionContinuidad(models.Model):
    estudiante = models.ForeignKey(Estudiante, on_delete=models.PROTECT)
    ciclo_destino = models.ForeignKey(CicloAcademico, on_delete=models.PROTECT)
    autorizada = models.BooleanField()
    materias_pendientes = models.JSONField()
    motivo = models.CharField(max_length=300)
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    fecha = models.DateTimeField()

    class Meta:
        ordering = ('-pk',)


class LoteAntecedentes(models.Model):
    huella = models.CharField(max_length=64, unique=True)
    preparado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    preparado_el = models.DateTimeField()
    filas = models.JSONField()
    cantidad = models.PositiveIntegerField()
    confirmado_el = models.DateTimeField(null=True)


class ValidacionColectiva(models.Model):
    clave = models.UUIDField(primary_key=True)
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField()
    fundamento = models.CharField(max_length=300)
    fecha = models.DateTimeField()
