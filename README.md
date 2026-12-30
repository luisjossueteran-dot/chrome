# NeonWave

Navegador experimental estilo Cyber-HUD construido con Python, pywebview y el
motor Edge WebView2 de Windows.

## Ejecutar en Windows

1. Instala Python 3.10 o posterior y el **Microsoft Edge WebView2 Runtime**.
2. Desde la carpeta del proyecto, ejecuta:

   ```powershell
   py -m pip install -r requirements.txt
   py main.py
   ```

El perfil persistente queda en `%LOCALAPPDATA%\NeonWave\WebView2`, separado de
las cookies y perfiles de Edge. Los datos del sitio y las sesiones se conservan
al cerrar la aplicación.

## Compilar

GitHub Actions compila `NeonWave.exe` en Windows en cada push y lo
publica como artefacto de la ejecución. Para compilar localmente:

```powershell
py -m pip install -r requirements.txt pyinstaller
pyinstaller --clean --noconfirm --onefile --windowed --name NeonWave --add-data "ui.html;." main.py
```

## Alcance del motor web

La app usa WebView2 para mostrar páginas y contenido embebido. Algunos sitios
impiden ser abiertos dentro de un `iframe`; el botón **Abrir fuera** los abre en
el navegador predeterminado. WebView2 conserva su aceleración por hardware
predeterminada. El modo HDD limita la caché configurada al iniciar
la aplicación y bloquea una lista pequeña de hosts conocidos cuando se
navegan directamente, pero no es un bloqueador de anuncios de subrecursos.
pywebview tampoco ofrece una API portable para suspender procesos del sistema.
El modo Turbo recoge memoria de Python y reduce actividad de la interfaz, sin
alterar procesos ajenos.
