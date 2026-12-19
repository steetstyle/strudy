@echo off
rem Strudy: eksikleri kurar, sunucuyu ve uygulamayi acar. Ayrintilar: reader\README.md
rem   strudy.cmd -Denetle   yalnizca neyin eksik oldugunu gosterir
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0strudy.ps1" %*
if errorlevel 1 (
  pause
  exit /b 1
)
