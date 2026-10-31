#!/bin/zsh
# ดับเบิลคลิกเพื่อเปิดหน้าเว็บสร้างคลิปสปอย (ปิดหน้าต่าง Terminal = ปิดโปรแกรม)
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
cd "$(dirname "$0")"
uv run recap.py
