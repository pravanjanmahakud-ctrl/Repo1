@echo off
REM Removes Hora Trader and its shortcuts. Your settings/profile in %APPDATA%\HoraTrader are kept.
setlocal
taskkill /IM HoraTrader.exe /F >nul 2>nul
rmdir /S /Q "%LOCALAPPDATA%\Programs\HoraTrader" 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { Remove-Item -ErrorAction SilentlyContinue (Join-Path $d 'Hora Trader.lnk') }"
echo Hora Trader removed. (Settings kept in %APPDATA%\HoraTrader - delete that folder to remove them too.)
pause
