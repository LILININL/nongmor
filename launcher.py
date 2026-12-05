# /// script
# requires-python = "==3.12.*"
# dependencies = ["psutil==7.2.2"]
# ///
"""ตัวเปิดโปรแกรม (เปิดโปรแกรม.bat): เปิดหน้าเว็บ แล้วรอคำสั่งในหน้าต่างนี้
r = เปิดใหม่ให้ใช้โค้ดล่าสุด (รีบิวด์)  q = ปิดโปรแกรม"""
import subprocess
import sys
from pathlib import Path

import psutil

ROOT = Path(__file__).parent
HELPERS = {"python.exe", "pythonw.exe", "uv.exe", "conhost.exe", "python", "uv"}  # ตัวโปรแกรมเอง ไม่ใช่งานที่กำลังทำ
HELP = "\n[ตัวเปิดโปรแกรม] พิมพ์ r แล้วกด Enter = เปิดใหม่ให้ใช้โค้ดล่าสุด · q = ปิดโปรแกรม\n"


def start():
    return subprocess.Popen(["uv", "run", str(ROOT / "app.py")], cwd=ROOT)


def busy(proc):
    """ชื่อโปรแกรมย่อยที่ทำงานอยู่ (ffmpeg, node, claude, codex, rclone...) = มีงานสร้าง/โพสต์คลิปค้างอยู่"""
    try:
        kids = psutil.Process(proc.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        return []
    names = []
    for kid in kids:
        try:
            if kid.name().lower() not in HELPERS:
                names.append(kid.name())
        except psutil.NoSuchProcess:
            continue
    return sorted(set(names))


def stop(proc):
    try:
        tree = psutil.Process(proc.pid)
        procs = [*tree.children(recursive=True), tree]
    except psutil.NoSuchProcess:
        return
    for p in procs:
        try:
            p.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(procs, timeout=10)
    for p in alive:
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass


def main():
    proc = start()
    print(HELP, flush=True)
    for line in sys.stdin:
        cmd = line.strip().lower()
        if cmd in {"r", "q"}:
            jobs = busy(proc)
            if jobs:  # กฎโปรเจกต์: ห้ามรีสตาร์ตตอนมีงานค้าง ถามก่อนเสมอ
                print(f"มีงานกำลังทำอยู่ ({', '.join(jobs)}) ถ้าทำต่อ งานนี้จะหยุดกลางคัน พิมพ์ y แล้ว Enter เพื่อยืนยัน หรือ Enter เฉยๆ เพื่อยกเลิก", flush=True)
                if sys.stdin.readline().strip().lower() != "y":
                    print("ยกเลิกแล้ว โปรแกรมยังทำงานต่อ" + HELP, flush=True)
                    continue
            stop(proc)
            if cmd == "q":
                print("ปิดโปรแกรมแล้ว", flush=True)
                return
            print("กำลังเปิดใหม่ด้วยโค้ดล่าสุด…", flush=True)
            proc = start()
            print(HELP, flush=True)
        elif cmd:
            print("ไม่รู้จักคำสั่งนี้" + HELP, flush=True)
    stop(proc)


if __name__ == "__main__":
    main()
