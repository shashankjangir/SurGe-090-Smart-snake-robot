@echo off
rem Works from any drive letter. Runs portable\check.ps1 with the Python stored on this drive.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0portable\check.ps1" %*
pause
