@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting Lingxi Listing 360 Workbench v4.0 on port 8765...
python server.py --host 0.0.0.0 --port 8765
pause
