@echo off
chcp 65001 >nul
cd /d "%~dp0"
title สนามทดลองบอททอง
echo กำลังเปิดสนามทดลองบอททอง กรุณารอสักครู่...
"%~dp0.venv\Scripts\python.exe" -u -X utf8 "%~dp0app.py"
pause
