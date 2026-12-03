@echo off
REM Build Hora Trader for Windows (run from the project folder in a normal cmd window).
REM Requires Python 3.11 (64-bit) from python.org with the "py" launcher.
setlocal
if not exist .venv (
    py -3.11 -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip || goto :error
pip install -r requirements-dev.txt || goto :error
python -m pytest -q || goto :error
pyinstaller --noconfirm hora_trader.spec || goto :error
echo.
echo Build finished: dist\HoraTrader\HoraTrader.exe
goto :eof
:error
echo Build failed with error %errorlevel%.
exit /b %errorlevel%
