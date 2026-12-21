@echo off
if not exist "%~dp0helper\install.ps1" (
  echo Extract the whole zip first, then run this file from the extracted folder.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0helper\install.ps1" -Uninstall
pause
