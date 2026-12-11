@echo off
setlocal
for %%I in ("%~dp0.") do set "AI_CONTENT_STUDIO_ROOT=%%~fI"
set "AV_FRAMEWORK_ROOT=%AI_CONTENT_STUDIO_ROOT%"
if exist "%AI_CONTENT_STUDIO_ROOT%\tools\.venv\Scripts\python.exe" set "HYPERFRAMES_PYTHON=%AI_CONTENT_STUDIO_ROOT%\tools\.venv\Scripts\python.exe"
if exist "%AI_CONTENT_STUDIO_ROOT%\tools\.venv\bin\python" set "HYPERFRAMES_PYTHON=%AI_CONTENT_STUDIO_ROOT%\tools\.venv\bin\python"
if exist "%AI_CONTENT_STUDIO_ROOT%\bin\whisper\Release\whisper-cli.exe" set "HYPERFRAMES_WHISPER_PATH=%AI_CONTENT_STUDIO_ROOT%\bin\whisper\Release\whisper-cli.exe"
if not defined HYPERFRAMES_CACHE_DIR set "HYPERFRAMES_CACHE_DIR=%USERPROFILE%\.cache\hyperframes"
pi %*
