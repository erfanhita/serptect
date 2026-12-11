@echo off

echo [SerpTect] Launching Chrome with CDP on port 9222 and TOOLS extension...

set CHROME_BIN="C:\Program Files\Google\Chrome\Application\chrome.exe"

if not exist %CHROME_BIN% set CHROME_BIN="C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"

set PROFILE_DIR="%~dp0..\.browser_profile"

set EXT_DIR="%~dp0..\TOOLS"

start "" %CHROME_BIN% --remote-debugging-port=9222 --user-data-dir="%PROFILE_DIR%" --load-extension="%EXT_DIR%" --disable-features=OptimizationGuideModelDownloading,OptimizationHintsFetching,OptimizationTargetPrediction,OptimizationHints https://shared-tools.example.com/member

echo Chrome started successfully.

