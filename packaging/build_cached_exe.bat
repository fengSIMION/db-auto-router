@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_cached_exe.ps1"
if errorlevel 1 (
  echo.
  echo DataPilot cached build failed. Please check the error above.
  pause
  exit /b 1
)
echo.
echo DataPilot cached build completed. See the EXE path printed above.
pause
