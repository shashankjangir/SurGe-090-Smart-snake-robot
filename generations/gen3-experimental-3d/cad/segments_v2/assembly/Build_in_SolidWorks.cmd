@echo off
rem Builds solidworks\FULL_SNAKE.SLDASM with 12 moving joints. Needs a working SolidWorks licence.
setlocal
set "HERE=%~dp0"
set "WORK=%TEMP%\surge-build-snake"
if not exist "%WORK%" mkdir "%WORK%"
set "SW="
for /f "tokens=3,*" %%a in ('%SystemRoot%\System32\reg.exe query "HKLM\SOFTWARE\SolidWorks" /s /v "SolidWorks Folder" 2^>nul ^| %SystemRoot%\System32\find.exe "REG_SZ"') do if exist "%%bapi\redist\SolidWorks.Interop.sldworks.dll" set "SW=%%b"
if not defined SW echo SolidWorks was not found on this PC.& pause & exit /b 1
copy /y "%SW%api\redist\SolidWorks.Interop.sldworks.dll" "%WORK%" >nul
copy /y "%SW%api\redist\SolidWorks.Interop.swconst.dll" "%WORK%" >nul
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /platform:x64 /out:"%WORK%\BuildSnake.exe" /r:"%WORK%\SolidWorks.Interop.sldworks.dll" /r:"%WORK%\SolidWorks.Interop.swconst.dll" "%HERE%BuildSnake.cs"
if errorlevel 1 echo Could not prepare the builder.& pause & exit /b 1
if "%~1"=="/check" echo Builder is ready.& exit /b 0
"%WORK%\BuildSnake.exe" "%HERE%."
pause
