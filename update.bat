@echo off
if not exist "%~dp0helper\update.ps1" (
  echo Extract the whole zip first, then run this file from the extracted folder.
  pause
  exit /b 1
)
rem One line on purpose: this file is replaced while it runs.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0helper\update.ps1" & pause & exit /b
