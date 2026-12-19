@echo off
call "%~dp0summarize.cmd" --watch %*
if errorlevel 1 pause
