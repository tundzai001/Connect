@echo off
setlocal

C:\nginx-1.28.0\nginx.exe -t -p C:\nginx-1.28.0 -c conf\nginx.conf
if errorlevel 1 exit /b 1

C:\nginx-1.28.0\nginx.exe -s reload -p C:\nginx-1.28.0 -c conf\nginx.conf
