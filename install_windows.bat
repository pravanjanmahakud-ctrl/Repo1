@echo off
REM ==========================================================================
REM  Hora Trader - one-click Windows installer
REM  Double-click this file. It will:
REM    1. find Python 3.11 (or install it with winget if missing)
REM    2. build HoraTrader.exe with PyInstaller
REM    3. install it to %LOCALAPPDATA%\Programs\HoraTrader
REM    4. add Desktop and Start Menu shortcuts
REM  No admin rights needed. Takes 3-10 minutes the first time.
REM ==========================================================================
setlocal
cd /d "%~dp0"
set "TARGET=%LOCALAPPDATA%\Programs\HoraTrader"
echo.
echo  ===== Hora Trader installer =====
echo.

REM ---- 1. locate Python 3.11 -------------------------------------------------
call :findpy
if defined PYEXE goto :havepy
echo Python 3.11 was not found. Installing it with winget...
winget install -e --id Python.Python.3.11 --scope user --accept-package-agreements --accept-source-agreements
call :findpy
if defined PYEXE goto :havepy
echo.
echo Could not find or install Python 3.11 automatically.
echo Please install "Python 3.11 (64-bit)" from https://www.python.org/downloads/windows/
echo then double-click this installer again.
pause
exit /b 1

:havepy
echo Using Python: %PYEXE%

REM ---- 2. build ------------------------------------------------------------------
if not exist .venv\Scripts\python.exe (
    echo Creating virtual environment...
    "%PYEXE%" -m venv .venv || goto :error
)
echo Installing dependencies (this can take a few minutes)...
.venv\Scripts\python.exe -m pip install --upgrade pip >nul || goto :error
.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller || goto :error
echo Building HoraTrader.exe...
.venv\Scripts\python.exe -m PyInstaller --noconfirm hora_trader.spec || goto :error

REM ---- 3. install ----------------------------------------------------------------
echo Installing to %TARGET% ...
taskkill /IM HoraTrader.exe /F >nul 2>nul
robocopy "dist\HoraTrader" "%TARGET%" /MIR /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto :error

REM ---- 4. shortcuts --------------------------------------------------------------
echo Creating shortcuts...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w = New-Object -ComObject WScript.Shell; foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { $l = $w.CreateShortcut((Join-Path $d 'Hora Trader.lnk')); $l.TargetPath = '%TARGET%\HoraTrader.exe'; $l.WorkingDirectory = '%TARGET%'; $l.Description = 'Vedic Hora timing assistant'; $l.Save() }"
if errorlevel 1 echo (Shortcut creation failed - you can still run %TARGET%\HoraTrader.exe)

echo.
echo  ===== Done! =====
echo  Hora Trader is installed. Use the "Hora Trader" icon on your Desktop
echo  or in the Start Menu. Starting it now...
start "" "%TARGET%\HoraTrader.exe"
echo.
pause
exit /b 0

REM ---- helpers -----------------------------------------------------------------------
:findpy
set "PYEXE="
for /f "delims=" %%i in ('py -3.11 -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if defined PYEXE exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if defined PYEXE exit /b 0
if exist "%ProgramFiles%\Python311\python.exe" set "PYEXE=%ProgramFiles%\Python311\python.exe"
exit /b 0

:error
echo.
echo Installation failed (error %errorlevel%). Scroll up to see the message.
pause
exit /b 1
