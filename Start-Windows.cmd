@echo off
pushd "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -X utf8 launch.py %*
) else (
  echo Run scripts\setup_windows.ps1 first. See README.md.
  pause
  popd
  exit /b 1
)
if errorlevel 1 pause
popd
