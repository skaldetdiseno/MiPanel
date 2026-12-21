@echo off
chcp 65001 >nul
title Programas que MiPanel puede abrir
cd /d "%~dp0"
py mipanel.py --apps
