@echo off
if not "%~1"=="" goto args
call "%~dp0scripts\acs.cmd" doctor
exit /b %errorlevel%
:args
call "%~dp0scripts\acs.cmd" %*
exit /b %errorlevel%
