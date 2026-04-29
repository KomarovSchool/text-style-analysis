@echo off
setlocal
set "ROOT=%~dp0"

if exist "%ROOT%.venv\Scripts\python.exe" (
    "%ROOT%.venv\Scripts\python.exe" "%ROOT%style_rose_tk_app.py"
    exit /b %ERRORLEVEL%
)

subst Z: "%ROOT%" >nul 2>nul
if exist "Z:\.venv-z\Scripts\python.exe" (
    "Z:\.venv-z\Scripts\python.exe" "Z:\style_rose_tk_app.py"
    exit /b %ERRORLEVEL%
)

python "%ROOT%style_rose_tk_app.py"
