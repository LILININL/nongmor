"""Startup-only MT5 Ctrl+E helper requested by the Demo account operator."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import time


class WindowsShortcut:
    def __init__(self):
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        signatures = {
            "EnumWindows": ([self.callback_type, wintypes.LPARAM], wintypes.BOOL),
            "IsWindowVisible": ([wintypes.HWND], wintypes.BOOL),
            "IsWindowEnabled": ([wintypes.HWND], wintypes.BOOL),
            "IsIconic": ([wintypes.HWND], wintypes.BOOL),
            "GetWindow": ([wintypes.HWND, wintypes.UINT], wintypes.HWND),
            "GetWindowThreadProcessId": ([wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            "GetWindowTextLengthW": ([wintypes.HWND], ctypes.c_int),
            "GetWindowTextW": ([wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            "GetForegroundWindow": ([], wintypes.HWND),
            "SetForegroundWindow": ([wintypes.HWND], wintypes.BOOL),
            "ShowWindow": ([wintypes.HWND, ctypes.c_int], wintypes.BOOL),
            "GetAsyncKeyState": ([ctypes.c_int], ctypes.c_short),
            "SendInput": ([wintypes.UINT, ctypes.c_void_p, ctypes.c_int], wintypes.UINT),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.user, name)
            function.argtypes, function.restype = args, result
        self.kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel.OpenProcess.restype = wintypes.HANDLE
        self.kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self.kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
        self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel.CloseHandle.restype = wintypes.BOOL

    def title(self, window):
        text = ctypes.create_unicode_buffer(self.user.GetWindowTextLengthW(window) + 1)
        self.user.GetWindowTextW(window, text, len(text))
        return text.value

    def _executable(self, window):
        pid = wintypes.DWORD()
        self.user.GetWindowThreadProcessId(window, ctypes.byref(pid))
        process = self.kernel.OpenProcess(0x1000, False, pid.value)
        if not process:
            return None
        try:
            text, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
            return text.value if self.kernel.QueryFullProcessImageNameW(process, 0, text, ctypes.byref(size)) else None
        finally:
            self.kernel.CloseHandle(process)

    def find(self, executable, prefix):
        wanted = str(Path(executable).resolve()).casefold()
        matches = []
        @self.callback_type
        def collect(window, unused):
            if (self.user.IsWindowVisible(window) and self.user.IsWindowEnabled(window)
                    and not self.user.GetWindow(window, 4) and self.title(window).startswith(prefix)):
                actual = self._executable(window)
                if actual and str(Path(actual).resolve()).casefold() == wanted:
                    matches.append(window)
            return True
        if not self.user.EnumWindows(collect, 0) or len(matches) != 1:
            raise RuntimeError("หา MT5 หน้าต่างหลักของ Demo ที่ผูกไว้ไม่ได้อย่างชัดเจน")
        return matches[0]

    def foreground(self):
        return self.user.GetForegroundWindow()

    def activate(self, window):
        if self.user.IsIconic(window):
            self.user.ShowWindow(window, 9)
        self.user.SetForegroundWindow(window)
        return self.foreground() == window

    def send_ctrl_e(self, window, prefix):
        # Never send a global shortcut unless the verified terminal still has focus.
        if self.foreground() != window or not self.title(window).startswith(prefix):
            raise RuntimeError("หน้าต่าง MT5 เปลี่ยนก่อนกดปุ่มลัด จึงยกเลิก")
        if any(self.user.GetAsyncKeyState(key) & 0x8000 for key in (0x10, 0x11, 0x12, 0x5B, 0x5C, 0x45)):
            raise RuntimeError("กำลังมีปุ่มบนคีย์บอร์ดถูกกดอยู่ จึงไม่ส่งปุ่มลัด")
        class Keyboard(ctypes.Structure):
            _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]
        class Mouse(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG), ("data", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]
        class Payload(ctypes.Union):
            _fields_ = [("keyboard", Keyboard), ("mouse", Mouse)]
        class Input(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("payload", Payload)]
        events = (Input * 4)(*[Input(1, Payload(keyboard=Keyboard(key, 0, flags, 0, 0)))
                               for key, flags in ((0x11, 0), (0x45, 0), (0x45, 2), (0x11, 2))])
        sent = self.user.SendInput(4, ctypes.byref(events), ctypes.sizeof(Input))
        if sent != 4:
            if sent:
                releases = (Input * 2)(events[2], events[3])
                self.user.SendInput(2, ctypes.byref(releases), ctypes.sizeof(Input))
            raise RuntimeError("Windows ไม่ยอมรับปุ่มลัดครบชุด ให้ตรวจปุ่ม Algo Trading")


def enable_at_startup(mt5, executable, guard, *, ui_factory=WindowsShortcut, pause=time.sleep):
    """Try once; a later manual switch-off must remain off until the next launch."""
    account = guard(require_permissions=False)
    terminal = mt5.terminal_info()
    if terminal is None:
        raise RuntimeError("อ่านสถานะ MT5 ก่อนเปิด Algo Trading ไม่ได้")
    if terminal.trade_allowed:
        return {"status": "already_enabled", "reason": "Algo Trading เปิดอยู่แล้ว"}
    if terminal.tradeapi_disabled:
        return {"status": "blocked", "reason": "MT5 ปิดสิทธิ์ Python API อยู่ ต้องเปิดสิทธิ์นี้ใน MT5 ก่อน"}
    prefix = f"{account.login} - {account.server}:"
    ui = None
    previous = window = None
    try:
        ui = ui_factory()
        window = ui.find(executable, prefix)
        previous = ui.foreground()
        if not ui.activate(window):
            raise RuntimeError("Windows ไม่อนุญาตให้เลือกหน้าต่าง MT5 จึงไม่ส่งปุ่มลัด")
        guard(require_permissions=False)
        if mt5.terminal_info().trade_allowed:
            return {"status": "already_enabled", "reason": "Algo Trading เปิดอยู่แล้ว"}
        ui.send_ctrl_e(window, prefix)
        for _ in range(20):
            pause(0.1)
            guard(require_permissions=False)
            state = mt5.terminal_info()
            if state is not None and state.trade_allowed:
                return {"status": "enabled", "reason": "เปิด Algo Trading อัตโนมัติสำเร็จ"}
        raise RuntimeError("ยังยืนยันการเปิด Algo Trading ไม่ได้ ให้ตรวจปุ่มใน MT5")
    except (OSError, AttributeError, RuntimeError) as exc:
        return {"status": "failed", "reason": str(exc)}
    finally:
        if ui is not None and previous and window and ui.foreground() == window:
            ui.activate(previous)
