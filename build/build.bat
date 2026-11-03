@echo off
rem Builds dist\BB_ethos\BB_ethos.exe (a folder: zip the whole folder to share it).
rem Run from the project folder:  build\build.bat
cd /d "%~dp0\.."
if not exist .venv\Scripts\python.exe (
    echo Create the environment first:  python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    exit /b 1
)
.venv\Scripts\python.exe -m PyInstaller build\BB_ethos.spec --noconfirm --distpath dist --workpath build\work
if errorlevel 1 exit /b 1
echo.
echo Built dist\BB_ethos\BB_ethos.exe
echo Quick check:  dist\BB_ethos\BB_ethos.exe --smoke-test %TEMP%\bb_smoke
