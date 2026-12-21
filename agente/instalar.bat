@echo off
chcp 65001 >nul
title Instalar MiPanel
cd /d "%~dp0"
echo.
echo  Instalando MiPanel...
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo  [!] No encontre Python.
  echo      Descargalo de https://www.python.org/downloads/ e instalalo.
  echo      En el instalador marca la casilla "Add python.exe to PATH".
  echo      Despues vuelve a abrir este archivo.
  echo.
  pause
  exit /b 1
)
py -m pip install --upgrade pip >nul
py -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo  [!] No se pudieron instalar las dependencias. Revisa tu conexion a internet.
  pause
  exit /b 1
)
echo.
echo  Instalando el modulo para ver que musica suena (opcional)...
py -m pip install winrt-runtime winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Media.Control
if errorlevel 1 echo  [i] No se pudo instalar. MiPanel funciona igual, pero sin mostrar el nombre de la cancion.
echo.
echo  Creando el acceso directo "MiPanel Ajustes" en el escritorio...
powershell -NoProfile -Command "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'MiPanel Ajustes.lnk')); $s.TargetPath=(Get-Command pyw.exe).Source; $s.Arguments='\"%~dp0mipanel.py\" --ajustes'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0mipanel.ico'; $s.Description='Configura los atajos y ajustes de MiPanel'; $s.Save()"
echo.
echo  ============================================================
echo   Listo. Abre MiPanel.bat para iniciarlo.
echo   Para editar los atajos usa "MiPanel Ajustes" en el escritorio.
echo   La primera vez Windows preguntara si permites el acceso a la
echo   red: marca "Redes privadas" y acepta.
echo  ============================================================
echo.
pause
