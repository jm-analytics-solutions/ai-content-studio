@echo off
setlocal
for %%I in ("%~dp0..") do set "ACS_ROOT=%%~fI"
set "ACS_PY=%ACS_ROOT%\tools\.venv\Scripts\python.exe"
if not exist "%ACS_PY%" set "ACS_PY=python.exe"
"%ACS_PY%" "%ACS_ROOT%\tools\acs.py" --root "%ACS_ROOT%" %*
exit /b %errorlevel%
