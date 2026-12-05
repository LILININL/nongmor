@echo off
rem ดับเบิลคลิกเพื่อเปิดหน้าเว็บสร้างคลิป (ปิดหน้าต่างนี้ = ปิดโปรแกรม)
rem ในหน้าต่างนี้: พิมพ์ r แล้ว Enter = เปิดใหม่ให้ใช้โค้ดล่าสุด, q = ปิดโปรแกรม (launcher.py)
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
uv run "%~dp0launcher.py"
