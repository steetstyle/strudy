@echo off
setlocal
call "%~dp0produce-all.cmd" --watch %*
if errorlevel 1 pause
