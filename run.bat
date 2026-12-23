@echo off
rem Sets up once, then runs the overlay. Options are passed through: run.bat --ports 1 2
setlocal
set "VENV=%USERPROFILE%\.bubble-theory\venv"
if not exist "%VENV%\Scripts\python.exe" py -3.12 -m venv "%VENV%" || exit /b 1
rem Install only when requirements.txt differs from what was last installed.
fc /b "%~dp0requirements.txt" "%VENV%\installed.txt" >nul 2>&1
if errorlevel 1 (
    "%VENV%\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt" || exit /b 1
    copy /y "%~dp0requirements.txt" "%VENV%\installed.txt" >nul
)
"%VENV%\Scripts\python.exe" "%~dp0overlay.py" %*
