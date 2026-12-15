"""
Vistas del módulo core de VidaSys-IBV.

Contiene:
- login_view: Vista de inicio de sesión.
- logout_view: Vista para cerrar sesión.
- dashboard: Vista del panel principal (temporal).
"""

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST


from .auditoria import registrar


@sensitive_post_parameters('password')
@require_http_methods(['GET', 'POST'])
def login_view(request):
    """
    Vista de inicio de sesión.

    Acepta:
    - GET:  Muestra el formulario de login.
    - POST: Procesa el formulario.

    El usuario puede iniciar sesión con:
    - Su número de usuario (ej: admin)
    - Su correo de acceso (ej: admin@ibv.local)
    """

    # Si el usuario ya está logueado, redirigir al dashboard
    if request.user.is_authenticated:
        return redirect("dashboard")

    # Si es una petición POST → procesar el formulario
    if request.method == "POST":
        identificador = request.POST.get("numero_usuario", "").strip()
        password = request.POST.get("password", "")

        # Validaciones básicas
        if not identificador or not password:
            return render(
                request,
                "core/login.html",
                {"error": "Por favor, complete todos los campos."},
            )

        # Intentar autenticar con número de usuario O correo
        usuario = None

        # Opción 1: Autenticar por número de usuario
        usuario = authenticate(request, username=identificador, password=password)

        # Opción 2: Si no funcionó, intentar por correo
        if usuario is None:
            from .models import Usuario

            try:
                # Buscar usuario por correo
                user_obj = Usuario.objects.get(correo_acceso=identificador)
                # Autenticar con su número de usuario real
                usuario = authenticate(
                    request, username=user_obj.numero_usuario, password=password
                )
            except Usuario.DoesNotExist:
                pass

        # Verificar si la autenticación fue exitosa
        if usuario is not None:
            # Verificar que la cuenta esté activa
            if usuario.is_active:
                with transaction.atomic():
                    login(request, usuario)
                    registrar(usuario, 'Acceso', 'Iniciar sesión', 'Cuenta', usuario.pk)
                numero_usuario = getattr(
                    usuario, "numero_usuario", usuario.get_username()
                )
                messages.success(request, f"¡Bienvenido, {numero_usuario}!")
                return redirect("dashboard")
            else:
                return render(
                    request,
                    "core/login.html",
                    {
                        "error": "Su cuenta está bloqueada o inactiva. Contacte a la administración."
                    },
                )
        else:
            return render(
                request,
                "core/login.html",
                {"error": "Usuario o contraseña incorrectos."},
            )

    # Si es GET → mostrar el formulario
    return render(request, "core/login.html")


@require_POST
def logout_view(request):
    """
    Vista para cerrar sesión.
    """
    if request.user.is_authenticated:
        with transaction.atomic():
            registrar(request.user, 'Acceso', 'Cerrar sesión', 'Cuenta', request.user.pk)
            logout(request)
    else:
        logout(request)
    return redirect("login")


@login_required
def dashboard(request):
    """
    Inicio institucional con accesos a las funciones disponibles para cada rol.
    No muestra estadísticas demostrativas ni amplía permisos de otras vistas.
    """
    if request.user.rol == 'PASTOR_PRINCIPAL':
        from .pastor_views import panel
        return panel(request)
    if request.user.rol == 'ESTUDIANTE':
        return redirect('portal_inicio')
    if request.user.rol in ('DIRECTORA','ADMINISTRADOR'):
        from .paneles_views import inicio
        return inicio(request)
    contexto={"usuario":request.user}
    if request.user.rol == 'MAESTRO' and request.user.is_active:
        from academico.presentacion_docente import resumenes_propios
        from django.db import DatabaseError
        try:
            contexto['cursos_docente'] = resumenes_propios(request.user)
        except DatabaseError:
            contexto['error_docente'] = 'No se pudieron consultar sus cursos. Intente desde Mis cursos.'
    return render(request, "core/dashboard.html", contexto)
