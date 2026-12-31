@echo off
rem Air souris. Developpe par TurtleDesert avec Claude Code.
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
python "%~dp0air_souris_v0.5.py"
if errorlevel 1 pause
