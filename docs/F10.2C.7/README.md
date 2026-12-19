# F10.2C.7 — Corrección del libro de calificaciones

## Diagnóstico

Se reprodujo el libro del commit b2025d1 en Chromium a 1366 × 768 con escala y densidad de píxel de 1. En la página inicial, el encabezado de la tabla empezaba a 1067.84 px con JavaScript y a 812.25 px sin JavaScript. Una vez en la tabla, el encabezado medía 63.98 px y la primera fila 73.89 px en ambos casos. La captura del defecto conserva el viewport, con desplazamiento hasta la tabla para mostrar su efecto.

El libro compacto conservaba las clases de la tabla anterior. El CSS docente combinaba anchos porcentuales por posición, anchos para columnas que habían cambiado y reglas móviles que convertían la tabla en bloques. La hoja institucional se cargaba al final y aportaba tamaños mínimos de controles y reglas de tabla. Los estilos competían en vez de definir un solo tamaño por columna. Además, el contexto del curso, su selector, el índice, la búsqueda y el guardado se apilaban antes de la cuadrícula. Estos bloques explican que la tabla quedara fuera del primer viewport incluso sin JavaScript.

El valor de aproximadamente 360 px comunicado desde Windows 11 no se reprodujo en el Chromium local con los archivos del commit base. Se probaron sesiones nuevas y la comprobación final descargó el CSS sin caché y comparó sus bytes con el archivo del repositorio.

## Cambios

- Una cuadrícula con columnas de ancho explícito y encabezados abreviados. La leyenda visible y los nombres accesibles identifican los nueve componentes.
- La identificación y el encabezado se mantienen fijos al desplazar la tabla. **Ampliar libro** contrae temporalmente la navegación lateral. La acción se revierte desde el mismo botón y se restablece al pasar a un viewport móvil.
- **Ver** abre las observaciones en un panel nativo. Al cerrarlo se conserva el valor dentro del mismo formulario. La búsqueda, la vista individual y el redimensionamiento conservan los controles originales.
- El selector del libro muestra el nombre de la materia en castellano y la página reserva espacio al navegar por anclas bajo la cabecera fija.
- Se retiraron las reglas obsoletas del libro del CSS compartido. Asistencia conserva su presentación, y el servidor mantiene el guardado por lote, las validaciones, versiones y permisos.

## Archivos funcionales y de verificación

| Archivo | Alcance |
|---|---|
| templates/academico/registrar_calificacion.html | Controles, cuadrícula y observaciones del libro |
| templates/academico/docente/selector_curso.html | Selector compacto del libro |
| static/css/calificaciones.css, static/css/docente.css | Dimensiones, desplazamiento, vista individual y eliminación de reglas antiguas del libro |
| static/js/calificaciones.js, static/js/docente.js | Modo ampliado, navegación a errores y apertura del panel |
| herramientas/verificar_libro_chromium.py | Comprobaciones de geometría, edición y guardado en Chromium |

Para repetir la prueba automatizada se requiere Playwright en el entorno de pruebas y un Chromium local. El verificador recibe un JSON privado de una DEMO sintética con la contraseña de demo-doc-01 y el mapa cursos con los identificadores de grupos de 1, 10, 30 y 50 estudiantes. Ejecútelo contra una instancia local desechable que permita guardar calificaciones.

    python herramientas/verificar_libro_chromium.py ruta-privada.json carpeta-evidencias --puerto 18808

## Actualización en Windows 11

Ejecute en PowerShell.

    Set-Location C:\Proyectos\vidasys-ibv
    git status --short
    git fetch origin refs/heads/fase-10-demo-institucional:refs/remotes/origin/fase-10-demo-institucional
    git switch fase-10-demo-institucional
    git merge --ff-only origin/fase-10-demo-institucional
    git log -1 --format='%H %s'
    $env:F10_NOMINA_ARCHIVO = Join-Path $env:LOCALAPPDATA 'VidaSYS-Demo-Privado\personal.json'
    .\.venv\Scripts\python.exe .\iniciar_demo_institucional.py

Abra http://127.0.0.1:8000/, ingrese como docente y abra un libro con estudiantes. En Chrome, use 100 % de zoom y Ctrl+F5 para recargar los archivos estáticos. Revise el modo normal y **Ampliar libro**. La validación definitiva queda a cargo del propietario en su equipo Windows 11.

[Capturas y resultados de verificación](../evidencias/F102C7/README.md)
