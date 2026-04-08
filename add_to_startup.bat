@echo off
:: Creates a shortcut in the Windows Startup folder so memmon runs on login.
set STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
set TARGET=%~dp0memmon.bat

powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell; ^
   $sc = $ws.CreateShortcut('%STARTUP%\memmon.lnk'); ^
   $sc.TargetPath = '%TARGET%'; ^
   $sc.WorkingDirectory = '%~dp0'; ^
   $sc.WindowStyle = 7; ^
   $sc.Save()"

echo Startup shortcut created at:
echo   %STARTUP%\memmon.lnk
pause
