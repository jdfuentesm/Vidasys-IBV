"""
URLs del módulo core de VidaSys-IBV.
"""

from django.urls import include, path

from . import views, portal, usuarios_views, paneles_views, pastor_views, configuracion, auditoria_views, ciclo_vida_views

urlpatterns = [
    path('configuracion/registros/<slug:entidad>/', ciclo_vida_views.registros,
         name='registros_institucionales'),
    path('configuracion/registros/<slug:entidad>/<int:identificador>/<slug:accion>/',
         ciclo_vida_views.operacion, name='operacion_institucional'),
    path('auditoria/', auditoria_views.bitacora, name='auditoria_institucional'),
    path('auditoria/<int:evento_id>/', auditoria_views.bitacora, name='auditoria_evento'),
    path('configuracion/', configuracion.centro, name='configuracion_institucional'),
    path('supervision/',pastor_views.panel,name='pastor_panel'),
    path('direccion/pendientes/',paneles_views.pendientes,name='direccion_pendientes'),
    path("reportes/", include("reportes.urls")),
    path("usuarios/", usuarios_views.listado, name="usuarios"),
    path("usuarios/docentes/<int:maestro_id>/vincular/", usuarios_views.vinculo_desde_maestro, name="usuarios_vincular_maestro"),
    path("usuarios/nuevo/", usuarios_views.formulario, name="usuarios_nuevo"),
    path("usuarios/<int:usuario_id>/editar/", usuarios_views.formulario, name="usuarios_editar"),
    path("usuarios/<int:usuario_id>/vincular/", usuarios_views.vinculo, name="usuarios_vincular"),
    path("usuarios/<int:usuario_id>/restablecer/", usuarios_views.restablecer, name="usuarios_restablecer"),
    path("mi-cuenta/contrasena/", usuarios_views.cambiar_password, name="cambiar_password"),
    path("portal/", portal.inicio, name="portal_inicio"),
    path("portal/academico/", portal.academico, name="portal_academico"),
    path("portal/cuenta/", portal.estado_cuenta, name="portal_cuenta"),
    path("portal/recibos/<int:pago_id>/", portal.recibo, name="portal_recibo"),
    # Login
    path("login/", views.login_view, name="login"),
    # Logout
    path("logout/", views.logout_view, name="logout"),
    # Dashboard (raíz)
    path("", views.dashboard, name="dashboard"),
]
