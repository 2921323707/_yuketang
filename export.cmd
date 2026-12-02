@echo off
chcp 65001 >nul
cd /d "%~dp0"

call :select_python
if errorlevel 1 goto python_error
%PYTHON_CMD% src\ykt_exporter_gui.py
goto end

:select_python
set "PYTHON_CMD="
where python >nul 2>nul
if errorlevel 1 goto try_py
call :check_interpreter python
if errorlevel 1 goto try_py
set "PYTHON_CMD=python"
exit /b 0

:try_py
where py >nul 2>nul
if errorlevel 1 exit /b 1
call :check_interpreter py -3
if errorlevel 1 exit /b 1
set "PYTHON_CMD=py -3"
exit /b 0

:check_interpreter
%* -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
exit /b %errorlevel%

:python_error
echo Python 3.10+ with tkinter was not found.
echo The python and py -3 launchers were checked.
echo Please install Python 3.10 or newer from https://www.python.org/downloads/
echo and make sure tkinter is included, then run this script again.

:end
if errorlevel 1 pause
