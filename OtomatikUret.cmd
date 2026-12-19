@echo off
setlocal
call "%~dp0TumunuUret.cmd" --watch %*
if errorlevel 1 pause
