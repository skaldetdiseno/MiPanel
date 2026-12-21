@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "DESTINO=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\MiPanel.lnk"
if exist "%DESTINO%" (
  del "%DESTINO%"
  echo  MiPanel ya NO se abrira al iniciar Windows.
) else (
  powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:APPDATA+'\Microsoft\Windows\Start Menu\Programs\Startup\MiPanel.lnk'); $s.TargetPath='pyw.exe'; $s.Arguments='\"%~dp0mipanel.py\"'; $s.WorkingDirectory='%~dp0'; $s.Save()"
  echo  Listo: MiPanel se abrira solo, sin ventana, cada vez que inicies Windows.
  echo  Vuelve a abrir este archivo para desactivarlo.
)
echo.
pause
