@echo off
set PYTHONNOUSERSITE=1
set PYTHONPATH=
set PYTHONHOME=
set "PY=%~dp0python\tools\python.exe"
if not exist "%PY%" set "PY=%~dp0.venv\Scripts\python.exe"
"%PY%" -u "%~dp0host.py" %*
