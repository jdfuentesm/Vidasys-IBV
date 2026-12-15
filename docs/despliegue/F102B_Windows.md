# VidaSYS-IBV · Demo de capacitación en Windows 11

## Actualizar la rama

Abra PowerShell en la cuenta de Windows que usará para la capacitación.

```powershell
Set-Location 'C:\Proyectos\vidasys-ibv'
git status --short
git fetch origin refs/heads/fase-10-demo-institucional:refs/remotes/origin/fase-10-demo-institucional
git switch fase-10-demo-institucional
git merge --ff-only origin/fase-10-demo-institucional
git log -1 --format='%H %s'
```

Si la rama aún no existe en el equipo, sustituya `git switch ...` por
`git switch --track origin/fase-10-demo-institucional`. Si Git impide
cambiar de rama por archivos locales o rechaza el avance rápido, conserve
esos cambios y resuelva el estado del checkout antes de continuar.

## Usar el entorno virtual existente

Ajuste el nombre solo si el entorno virtual tiene otro directorio.

```powershell
$python = '.\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { $python = '.\venv\Scripts\python.exe' }
& $python --version
& $python -m pip install -r requirements.txt
```

La versión esperada es Python 3.12. Si ambos nombres faltan y necesita un entorno
nuevo, ejecute `py -3.12 -m venv .venv` y use el primer valor de `$python`.

## Preparar la nómina privada

Si ya tiene el archivo privado, configure `F10_NOMINA_ARCHIVO` con su ruta.
Para crear uno nuevo, use una carpeta de su perfil de Windows fuera del
repositorio y sin sincronización pública:

```powershell
$privado = Join-Path $env:LOCALAPPDATA 'VidaSYS-Demo-Privado'
New-Item -ItemType Directory -Force -Path $privado | Out-Null
$env:F10_NOMINA_ARCHIVO = Join-Path $privado 'personal.json'
notepad $env:F10_NOMINA_ARCHIVO
```

Pegue esta estructura y sustituya cada texto de ejemplo con la nómina
aprobada. La secuencia `01` a `10` corresponde al orden oficial de docentes
del documento F10. Guarde como JSON UTF-8, fuera de Git y de estáticos.

```json
{
  "personal": {
    "demo-admin": "NOMBRE COMPLETO",
    "demo-pastor": "NOMBRE COMPLETO",
    "demo-directora": "NOMBRE COMPLETO",
    "demo-secretaria-general": "NOMBRE COMPLETO",
    "demo-secretaria-local": "NOMBRE COMPLETO"
  },
  "docentes": {
    "01": ["NOMBRES", "APELLIDOS"],
    "02": ["NOMBRES", "APELLIDOS"],
    "03": ["NOMBRES", "APELLIDOS"],
    "04": ["NOMBRES", "APELLIDOS"],
    "05": ["NOMBRES", "APELLIDOS"],
    "06": ["NOMBRES", "APELLIDOS"],
    "07": ["NOMBRES", "APELLIDOS"],
    "08": ["NOMBRES", "APELLIDOS"],
    "09": ["NOMBRES", "APELLIDOS"],
    "10": ["NOMBRES", "APELLIDOS"]
  }
}
```

## Ejecutar y consultar credenciales

```powershell
& $python .\iniciar_demo_institucional.py --comprobar
& $python .\iniciar_demo_institucional.py
```

Abra `http://127.0.0.1:8000/login/`. El servidor muestra la ruta del archivo
temporal de claves. Desde una segunda terminal **privada**, copie solo la
clave de la cuenta que vaya a usar:

```powershell
$ruta = Read-Host 'Ruta del archivo temporal que mostró el servidor'
$cuentas = Get-Content -LiteralPath $ruta -Raw | ConvertFrom-Json
$cuentas.'demo-directora' | Set-Clipboard
```

Pegue la clave en el formulario y limpie el portapapeles con
`Set-Clipboard -Value ''`. Distribuya las claves individualmente. Use
`Ctrl+C` en la primera terminal para detener. Vuelva a ejecutar el comando
para reiniciar. El arranque genera datos y claves nuevos en memoria; en caso
de terminación abrupta, borre manualmente el archivo de claves correspondiente.

## Acceso por LAN privada

1. Detenga el servidor anterior. Consulte la IPv4 del equipo con
   `Get-NetIPConfiguration`. Elija la de su red privada de capacitación.
2. Con los dispositivos autorizados en esa misma red, ejecute, sustituyendo
   el ejemplo con la IP real:

   ```powershell
   & $python .\iniciar_demo_institucional.py --lan 192.168.1.25
   ```

3. Abra `http://192.168.1.25:8000/login/` desde el otro dispositivo. El
   servidor se enlaza únicamente a esa IP. Si el firewall bloquea el acceso,
   la persona administradora del equipo puede permitir TCP 8000 para el perfil
   **Privado**, limitado a las IP de los dispositivos autorizados.
4. Cierre el acceso con `Ctrl+C` y retire cualquier regla temporal de firewall.
   El servidor local usa HTTP. Limite este modo a una red controlada, sin
   reenvío del puerto hacia Internet, y use solo las claves de esa sesión DEMO.

## Elegir la modalidad local

Con el entorno virtual y `F10_NOMINA_ARCHIVO` ya configurados:

```powershell
# Completa, con el escenario y la fecha simulada de 2027
& $python .\iniciar_demo_institucional.py

# Limpia, con personal, catálogo de materias y conceptos de cobro
& $python .\iniciar_demo_institucional.py --limpia

# Verificación sin abrir el servidor
& $python .\iniciar_demo_institucional.py --comprobar
& $python .\iniciar_demo_institucional.py --limpia --comprobar
```

Detenga la modalidad anterior con `Ctrl+C` antes de iniciar otra. Ambas
comparten la nómina privada, la franja DEMO, las credenciales individuales
temporales y SQLite en memoria. La modalidad limpia usa la fecha real y
parte sin estudiantes, períodos, programación ni operaciones. Para usarla
en LAN privada, combine `--limpia --lan 192.168.1.25` con la IP del equipo.

Para configurar desde cero, abra **Programación académica** como Dirección,
cree un período y confirme su oferta. Después, use **Calendario financiero**
y **Estudiantes** con una cuenta autorizada. Los conceptos Matrícula y
Mensualidad ya están disponibles para seleccionar.

### Actualizar y ejecutar F10.2C.2

```powershell
Set-Location 'C:\Proyectos\vidasys-ibv'
git fetch origin refs/heads/fase-10-demo-institucional:refs/remotes/origin/fase-10-demo-institucional
git switch fase-10-demo-institucional
git merge --ff-only origin/fase-10-demo-institucional
$env:F10_NOMINA_ARCHIVO = Join-Path $env:LOCALAPPDATA 'VidaSYS-Demo-Privado\personal.json'
& .\.venv\Scripts\python.exe .\iniciar_demo_institucional.py --limpia
```

Abra `http://127.0.0.1:8000/login/`. Use la ruta de claves que imprime **esta ejecución**. Tras `Ctrl+C`, inicie el lanzador sin `--limpia` para cargar la DEMO completa. El procedimiento para consultar una clave individual está en **Ejecutar y consultar credenciales**.
