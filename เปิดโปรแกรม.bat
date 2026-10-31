@echo off
rem ดับเบิลคลิกเพื่อเปิดหน้าเว็บสร้างคลิป (ปิดหน้าต่างนี้ = ปิดโปรแกรม)
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
uv run "%~dp0app.py"
