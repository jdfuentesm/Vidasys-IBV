from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.http import HttpResponseRedirect
from core.tiempo import ahora
from django.utils import timezone

from .flujo_forms import MatriculaAutomaticaAdminForm
from .models import (
    Asistencia,
    Calificacion,
    CicloAcademico,
    Curso,
    Estudiante,
    InscripcionCurso,
    Maestro,
    Materia,
    Matricula,
    PlanAcademico,
    SesionClase,
)


class ProteccionCursoCerradoAdmin(admin.ModelAdmin):
    """La consola técnica no autoriza correcciones de cursos cerrados."""
    def curso_de(self, obj):
        return obj if isinstance(obj, Curso) else obj.curso if isinstance(obj, (SesionClase, InscripcionCurso)) else obj.inscripcion.curso

    def has_change_permission(self, request, obj=None):
        if obj is not None and self.curso_de(obj).estado in ('FINALIZADO', 'CANCELADO'):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and self.curso_de(obj).estado in ('FINALIZADO', 'CANCELADO'):
            return False
        return super().has_delete_permission(request, obj)

    def get_actions(self, request):
        acciones = super().get_actions(request)
        # El borrado masivo no evalúa el permiso por cada objeto.
        acciones.pop('delete_selected', None)
        return acciones


@admin.register(Estudiante)
class EstudianteAdmin(admin.ModelAdmin):
    # Los vínculos se confirman desde Usuarios y accesos; no se reasignan aquí.
    readonly_fields = ('usuario', 'codigo_estudiante')

    list_display = (
        "codigo_estudiante",
        "nombres",
        "apellidos",
        "correo",
        "telefono",
        "fecha_ingreso",
        "estado",
    )

    search_fields = (
        "codigo_estudiante",
        "nombres",
        "apellidos",
        "correo",
    )

    list_filter = (
        "estado",
        "fecha_ingreso",
    )

    ordering = (
        "apellidos",
        "nombres",
    )


@admin.register(Maestro)
class MaestroAdmin(admin.ModelAdmin):
    list_display = (
        "nombres",
        "apellidos",
        "correo",
        "telefono",
        "pais",
        "estado",
    )

    search_fields = (
        "nombres",
        "apellidos",
        "correo",
    )

    list_filter = (
        "estado",
        "pais",
    )

    ordering = (
        "apellidos",
        "nombres",
    )


@admin.register(Materia)
class MateriaAdmin(admin.ModelAdmin):
    list_display = (
        "codigo_materia",
        "nombre",
        "estado",
    )

    search_fields = (
        "codigo_materia",
        "nombre",
    )

    list_filter = ("estado",)

    ordering = ("nombre",)


@admin.register(CicloAcademico)
class CicloAcademicoAdmin(admin.ModelAdmin):
    def get_readonly_fields(self, request, obj=None):
        if obj and (obj.matriculas.exists() or obj.cursos.exists()
                    or PlanAcademico.objects.filter(ciclo=obj).exists()):
            return ('numero_ciclo', 'anio', 'fecha_inicio', 'fecha_fin')
        return super().get_readonly_fields(request, obj)


    list_display = (
        "nombre",
        "numero_ciclo",
        "fecha_inicio",
        "fecha_fin",
        "estado",
    )

    search_fields = ("nombre",)

    list_filter = (
        "estado",
        "fecha_inicio",
    )

    ordering = ("-fecha_inicio",)


@admin.register(Curso)
class CursoAdmin(ProteccionCursoCerradoAdmin):
    def has_delete_permission(self, request, obj=None):
        return (super().has_delete_permission(request, obj)
                and not (obj and (obj.distribucion_bloqueada() or obj.sesiones.exists())))


    def get_form(self, request, obj=None, **kwargs):
        base = super().get_form(request, obj, **kwargs)
        class CursoSinCierreTecnicoForm(base):
            def clean(self):
                datos = super().clean()
                if datos.get('estado') == 'FINALIZADO' and (obj is None or obj.estado != 'FINALIZADO'):
                    raise ValidationError('El cierre académico debe realizarse desde el flujo institucional docente, con asistencia y notas completas.')
                return datos
        return CursoSinCierreTecnicoForm

    list_display = (
        "materia",
        "maestro",
        "ciclo",
        "fecha_inicio",
        "fecha_fin",
        "modalidad",
        "estado",
    )

    search_fields = (
        "materia__codigo_materia",
        "materia__nombre",
        "maestro__nombres",
        "maestro__apellidos",
    )

    list_filter = (
        "estado",
        "modalidad",
        "ciclo",
    )

    autocomplete_fields = (
        "materia",
        "maestro",
        "ciclo",
    )

    ordering = ("-fecha_inicio",)


@admin.register(Matricula)
class MatriculaAdmin(admin.ModelAdmin):
    form = MatriculaAutomaticaAdminForm

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except ValidationError as error:
            self.message_user(request, "No se guardó la matrícula. " + " ".join(error.messages), level=messages.ERROR)
            return HttpResponseRedirect(request.path)
        except DatabaseError:
            self.message_user(request, "No se pudo guardar la matrícula; recargue y revise la configuración. No se guardó parcialmente.", level=messages.ERROR)
            return HttpResponseRedirect(request.path)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return ('estudiante', 'ciclo', 'numero_matricula', 'fecha_matricula', 'estado')
        return super().get_readonly_fields(request, obj)

    def save_model(self, request, obj, form, change):
        if not change:
            if obj.estado != 'ACTIVA':
                raise ValidationError('Las altas ordinarias se registran como activas mediante la matrícula institucional.')
            from .flujo import matricular
            matricula, _, _ = matricular(actor=request.user, estudiante=obj.estudiante, ciclo=obj.ciclo,
                numero_matricula=obj.numero_matricula, fecha_matricula=obj.fecha_matricula,
                observaciones=obj.observaciones)
            obj.pk = matricula.pk
            obj._state.adding = False
            obj._state.db = matricula._state.db
        else:
            super().save_model(request,obj,form,change)

    list_display = (
        "numero_matricula",
        "estudiante",
        "ciclo",
        "fecha_matricula",
        "estado",
    )

    search_fields = (
        "numero_matricula",
        "estudiante__codigo_estudiante",
        "estudiante__nombres",
        "estudiante__apellidos",
    )

    list_filter = (
        "estado",
        "ciclo",
        "fecha_matricula",
    )

    autocomplete_fields = (
        "estudiante",
        "ciclo",
    )

    ordering = ("-fecha_matricula",)


@admin.register(InscripcionCurso)
class InscripcionCursoAdmin(ProteccionCursoCerradoAdmin):
    list_display = (
        "matricula",
        "curso",
        "fecha_inscripcion",
        "estado",
        "fecha_cierre",
    )

    search_fields = (
        "matricula__numero_matricula",
        "matricula__estudiante__codigo_estudiante",
        "matricula__estudiante__nombres",
        "matricula__estudiante__apellidos",
        "curso__materia__nombre",
    )

    list_filter = (
        "estado",
        "curso",
        "fecha_inscripcion",
    )

    autocomplete_fields = (
        "matricula",
        "curso",
    )

    ordering = ("-fecha_inscripcion",)


@admin.register(SesionClase)
class SesionClaseAdmin(ProteccionCursoCerradoAdmin):
    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.estado in ('IMPARTIDA', 'CANCELADA'):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        # No convertir eliminación técnica en una cancelación sin trazabilidad.
        return False

    list_display = (
        "curso",
        "numero_clase",
        "fecha",
        "hora_inicio",
        "hora_fin",
        "estado",
        "es_extraordinaria",
        "usuario_autoriza",
    )

    search_fields = (
        "curso__materia__nombre",
        "curso__maestro__nombres",
        "curso__maestro__apellidos",
        "motivo_extension",
    )

    list_filter = (
        "estado",
        "es_extraordinaria",
        "fecha",
        "curso",
    )

    readonly_fields = (
        "es_extraordinaria",
        "usuario_autoriza",
        "fecha_autorizacion",
    )

    autocomplete_fields = (
        "curso",
        "usuario_autoriza",
    )

    fieldsets = (
        (
            "Información de la sesión",
            {
                "fields": (
                    "curso",
                    "numero_clase",
                    "fecha",
                    "hora_inicio",
                    "hora_fin",
                    "estado",
                    "observaciones",
                )
            },
        ),
        (
            "Extensión extraordinaria",
            {
                "fields": (
                    "es_extraordinaria",
                    "motivo_extension",
                    "usuario_autoriza",
                    "fecha_autorizacion",
                ),
                "description": (
                    "Esta sección solamente aplica para las clases 7 y 8. "
                    "La autorización debe corresponder a la directora."
                ),
            },
        ),
    )

    ordering = (
        "-fecha",
        "numero_clase",
    )

    def get_form(self, request, obj=None, **kwargs):
        formulario_base = super().get_form(request, obj, **kwargs)
        usuario_actual = request.user

        class SesionClaseSeguraForm(formulario_base):
            def clean(self):
                datos = super().clean()
                numero_clase = datos.get("numero_clase")
                anterior = SesionClase.objects.filter(pk=self.instance.pk).first() if self.instance.pk else None
                if datos.get('estado') == 'CANCELADA' and (anterior is None or anterior.estado != 'CANCELADA'):
                    raise ValidationError('Solo Dirección puede aprobar una cancelación con trazabilidad. El flujo de solicitudes está pendiente de aprobación técnica; no se puede cancelar desde Django Admin.')

                if numero_clase is None:
                    return datos

                if numero_clase in (7, 8):
                    self.instance.es_extraordinaria = True
                    self.instance.usuario_autoriza = usuario_actual
                    self.instance.fecha_autorizacion = ahora()

                else:
                    self.instance.es_extraordinaria = False
                    self.instance.usuario_autoriza = None
                    self.instance.fecha_autorizacion = None
                    self.instance.motivo_extension = None
                    datos["motivo_extension"] = None

                return datos

        return SesionClaseSeguraForm

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "usuario_autoriza":
            kwargs["queryset"] = db_field.remote_field.model.objects.filter(
                rol="DIRECTORA",
                estado_cuenta="ACTIVA",
            )

        return super().formfield_for_foreignkey(
            db_field,
            request,
            **kwargs,
        )


@admin.register(Asistencia)
class AsistenciaAdmin(ProteccionCursoCerradoAdmin):
    list_display = (
        "inscripcion",
        "sesion",
        "estado_asistencia",
    )

    search_fields = (
        "inscripcion__matricula__numero_matricula",
        "inscripcion__matricula__estudiante__codigo_estudiante",
        "inscripcion__matricula__estudiante__nombres",
        "inscripcion__matricula__estudiante__apellidos",
    )

    list_filter = (
        "estado_asistencia",
        "sesion__fecha",
    )

    autocomplete_fields = (
        "inscripcion",
        "sesion",
    )


@admin.register(Calificacion)
class CalificacionAdmin(ProteccionCursoCerradoAdmin):
    list_display = (
        "inscripcion",
        "nota_final",
        "fecha_registro",
        "estado",
    )

    search_fields = (
        "inscripcion__matricula__numero_matricula",
        "inscripcion__matricula__estudiante__codigo_estudiante",
        "inscripcion__matricula__estudiante__nombres",
        "inscripcion__matricula__estudiante__apellidos",
        "inscripcion__curso__materia__nombre",
    )

    list_filter = (
        "estado",
        "fecha_registro",
    )

    autocomplete_fields = ("inscripcion",)

    ordering = ("-fecha_registro",)
