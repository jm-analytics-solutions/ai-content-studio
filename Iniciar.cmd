@echo off
call "%~dp0scripts\acs.cmd" start %*
exit /b %errorlevel%
