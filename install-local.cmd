@echo off
cd /d "%~dp0"
python -m venv .venv
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo Ready. Run start.cmd
pause
exit /b 0
:fail
echo Installation failed. Check Python 3.11/3.12 and network access.
pause
exit /b 1
