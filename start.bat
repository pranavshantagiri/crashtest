@echo off
rem CrashTest: start the dashboard (double-click this file).
cd /d "%~dp0"
python -m crashtest %*
pause
