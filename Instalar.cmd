@echo off
setlocal
if "%~1"=="" goto choose
call "%~dp0scripts\powershell.cmd" "%~dp0scripts\install.ps1" %*
exit /b %errorlevel%
:choose
call "%~dp0scripts\powershell.cmd" "%~dp0scripts\install.ps1" -ChooseModules
exit /b %errorlevel%
