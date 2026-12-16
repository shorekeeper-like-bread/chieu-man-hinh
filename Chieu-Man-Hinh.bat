@echo off
rem Bam dup de mo app chieu man hinh.
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw -3 "%~dp0mirror_app.py"
) else (
    start "" pythonw "%~dp0mirror_app.py"
)
