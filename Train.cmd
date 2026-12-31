@echo off
rem Works from any drive letter. Runs portable\train.ps1 with the Python stored on this drive.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0portable\train.ps1" %*
pause
