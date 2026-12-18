from django.urls import path

from . import views, flujo_views, estudiante_views, solicitudes_views, planes_views, catalogo_views

urlpatterns = [
    path('configuracion/materias/<int:pk>/', catalogo_views.materias, name='catalogo_materia_editar'),
    path('configuracion/maestros/', catalogo_views.maestros, name='catalogo_maestros'),
    path('configuracion/maestros/<int:pk>/', catalogo_views.maestros, name='catalogo_maestro_editar'),
    path('configuracion/materias/', catalogo_views.materias, name='catalogo_materias'),
    path('estudiantes/<int:estudiante_id>/fotografia/', estudiante_views.estudiante_fotografia,
         name='estudiante_fotografia'),
    path('direccion/programacion/', planes_views.programacion, name='planes_academicos'),
    path('direccion/programacion/<int:ciclo_id>/', planes_views.programacion, name='plan_periodo'),
    path('inscripciones/<int:inscripcion_id>/solicitar-correccion/', solicitudes_views.nueva_correccion, name='solicitar_correccion'),
    path('solicitudes-academicas/', solicitudes_views.bandeja, name='solicitudes_academicas'),
    path('solicitudes-academicas/<int:solicitud_id>/', solicitudes_views.detalle, name='solicitud_academica'),
    path('sesiones/<int:sesion_id>/solicitar-cancelacion/', solicitudes_views.nueva_solicitud, name='solicitar_cancelacion'),
    path('cursos/<int:curso_id>/sesiones/<int:sesion_id>/', flujo_views.gestionar_sesion, name='gestionar_sesion'),
    path("estudiantes/", estudiante_views.estudiantes, name="estudiantes"),
    path("estudiantes/nuevo/", estudiante_views.estudiante_formulario, name="estudiante_nuevo"),
    path("estudiantes/<int:estudiante_id>/", estudiante_views.estudiante_expediente, name="estudiante_expediente"),
    path("estudiantes/<int:estudiante_id>/editar/", estudiante_views.estudiante_formulario, name="estudiante_editar"),
    path("estudiantes/<int:estudiante_id>/matricular/", flujo_views.matricula_secretaria, name="estudiante_matricular"),
    path("matriculas/<int:matricula_id>/ficha/", estudiante_views.ficha_matricula, name="ficha_matricula"),
    path("matriculas/nueva/", flujo_views.matricula_secretaria, name="matricula_secretaria"),
    path("mis-cursos/", flujo_views.mis_cursos, name="mis_cursos"),
    path("cursos/<int:curso_id>/programar/", flujo_views.programar_sesiones, name="programar_sesiones"),
    path("cursos/<int:curso_id>/cierre/", flujo_views.cierre_curso, name="cierre_curso"),
    path("asistencia/", views.registrar_asistencia, name="registrar_asistencia"),
    path(
        "autorizar-clase/",
        views.autorizar_clase_extraordinaria,
        name="autorizar_clase_extraordinaria",
    ),
    path("calificacion/", views.registrar_calificacion, name="registrar_calificacion"),
]
