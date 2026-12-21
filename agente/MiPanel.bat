@echo off
chcp 65001 >nul
title MiPanel
cd /d "%~dp0"
py mipanel.py
echo.
echo  MiPanel se detuvo.
pause
