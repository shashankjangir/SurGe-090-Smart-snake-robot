@echo off
rem Works from any drive letter. Runs portable\dashboard.ps1 with the Python stored on this drive.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0portable\dashboard.ps1" %*
pause
