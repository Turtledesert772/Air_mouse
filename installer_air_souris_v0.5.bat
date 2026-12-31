@echo off
rem Air souris : installation. Developpe par TurtleDesert avec Claude Code.
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
python -m pip install mediapipe
if errorlevel 1 goto fin
python "%~dp0air_souris_v0.5.py" --test
:fin
pause
