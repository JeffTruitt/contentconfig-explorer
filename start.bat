@echo off
REM Launches the ContentConfig Explorer with a local web server so the live
REM Data Component API calls work (file:// origin is blocked by CORS).

set PORT=8765
cd /d "%~dp0"
echo Starting local web server on http://localhost:%PORT%
echo Serving from: %CD%
echo Press Ctrl+C in this window to stop.
start "" http://localhost:%PORT%/index.html
python -m http.server %PORT%
