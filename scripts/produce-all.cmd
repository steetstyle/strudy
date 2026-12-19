@echo off
setlocal
if not defined STRUDY_HOME set "STRUDY_HOME=%USERPROFILE%\.strudy"
set "PYTHONUTF8=1"
set "HF_HUB_OFFLINE=1"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "TRANSFORMERS_OFFLINE=1"
set "OMP_NUM_THREADS=4"
set "MKL_NUM_THREADS=4"
set "PY=%STRUDY_HOME%\main\Scripts\python.exe"
if not exist "%PY%" (
  echo Python ortami bulunamadi. reader\README.md dosyasina bakin.
  pause
  exit /b 1
)
"%PY%" -u "%~dp0..\reader\produce.py" %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" echo Islem tamamlanamadi. Yukaridaki kaydi kontrol edin.
if "%RESULT%"=="0" if /i not "%~1"=="--stop" if /i not "%~1"=="--watch" echo Tum kayitlar dogrulandi.
if "%~1"=="" pause
exit /b %RESULT%
