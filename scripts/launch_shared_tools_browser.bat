@echo off
echo [SerpTect] Launching local Chromium with CDP on 127.0.0.1:9222...
set CHROME_BIN="C:\Program Files\Google\Chrome\Application\chrome.exe"
if not exist %CHROME_BIN% set CHROME_BIN="C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
set PROFILE_DIR="%~dp0..\.browser_profile"
start "" %CHROME_BIN% --remote-debugging-port=9222 --remote-debugging-address=127.0.0.1 --user-data-dir="%PROFILE_DIR%"
echo Chrome started successfully.
