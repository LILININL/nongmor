"""เปิด Alumilite ตัวใหม่แทนตัวเก่า โดยแตะเฉพาะโปรเซสของโปรเจกต์นี้"""
import os
import re
from pathlib import Path

import psutil

PREPARED = False


def is_project_app(command, cwd, root):
    if not command or Path(command[0]).stem.lower() not in {'python', 'pythonw', 'uv', 'python3', 'python3.12'}:
        return False
    for arg in command[1:]:
        if Path(arg).name.lower() == 'app.py':
            target = Path(arg) if Path(arg).is_absolute() else Path(cwd) / arg
            if target.resolve() == (root / 'app.py').resolve():
                return True
    if Path(cwd).resolve() == root.resolve() and '-c' in command:
        index = command.index('-c') + 1
        code = command[index] if index < len(command) else ''
        return bool(re.search(r'\bimport\s+app\b', code) and re.search(r'\bapp\.(?:ui\.)?launch\s*\(', code))
    return False


def restart_previous_instances(root=None):
    global PREPARED
    if PREPARED:
        return []
    root = Path(root or Path(__file__).parent).resolve()
    current = psutil.Process(os.getpid())
    protected = {current.pid, *(p.pid for p in current.parents())}
    targets = {}
    for process in psutil.process_iter(['pid', 'name']):
        if process.pid in protected:
            continue
        try:
            if not is_project_app(process.cmdline(), process.cwd(), root):
                continue
            for child in reversed(process.children(recursive=True)):
                if child.pid not in protected:
                    targets[child.pid] = child
            targets[process.pid] = process
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    for process in targets.values():
        try:
            process.terminate()
        except psutil.NoSuchProcess:
            pass
        except psutil.AccessDenied as e:
            raise RuntimeError('ปิดโปรแกรมตัวเก่าไม่ได้ กรุณาปิดหน้าต่าง Alumilite เดิมก่อน แล้วเปิดใหม่') from e
    _, alive = psutil.wait_procs(list(targets.values()), timeout=5)
    if alive:
        raise RuntimeError('โปรแกรมตัวเก่ายังปิดไม่เสร็จ กรุณารอสักครู่แล้วเปิดใหม่')
    PREPARED = True
    if targets:
        print('ปิด Alumilite ตัวเก่าและงานที่ค้างแล้ว กำลังเปิดตัวใหม่…', flush=True)
    return list(targets)
