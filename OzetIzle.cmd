@echo off
call "%~dp0Ozetle.cmd" --watch %*
if errorlevel 1 pause
