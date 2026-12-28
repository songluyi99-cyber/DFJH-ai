@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sync_zhongtai.ps1" %*
exit /b %ERRORLEVEL%
