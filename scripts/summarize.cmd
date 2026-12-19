@echo off
setlocal
set "STRUDY_OUTPUT=%~dp0..\output\updated"
set "HF_HUB_OFFLINE=1"
set "PYTHONUTF8=1"
set "TOKENIZERS_PARALLELISM=false"
set "STRUDY_CPU=1"
set "CUDA_VISIBLE_DEVICES=-1"
if not defined STRUDY_HOME set "STRUDY_HOME=%USERPROFILE%\.strudy"
set "PY=%STRUDY_HOME%\main\Scripts\python.exe"
if not exist "%PY%" (
  echo Python ortami bulunamadi. reader\README.md dosyasina bakin.
  pause
  exit /b 1
)
if "%~1"=="" (
  "%PY%" "%~dp0..\reader\summarize.py" --library --local
  if errorlevel 1 (
    pause
    exit /b 1
  )
  echo Ozetler hazir. Acik oynaticiyi yenileyin.
  pause
) else (
  "%PY%" "%~dp0..\reader\summarize.py" %*
)
