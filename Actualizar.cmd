@echo off
call "%~dp0scripts\powershell.cmd" "%~dp0scripts\update.ps1" %*
exit /b %errorlevel%
