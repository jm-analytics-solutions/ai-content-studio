@echo off
call "%~dp0scripts\acs.cmd" configure %*
exit /b %errorlevel%
