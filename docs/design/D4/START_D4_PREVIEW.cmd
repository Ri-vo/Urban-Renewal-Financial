@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 start_preview.py
  goto finished
)
where python >nul 2>nul
if not errorlevel 1 (
  python start_preview.py
  goto finished
)
echo Python 3 is not available. Use the existing repository preview or install Python from python.org.
:finished
pause
