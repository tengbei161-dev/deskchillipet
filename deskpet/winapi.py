# -*- coding: utf-8 -*-
"""Windows helpers via ctypes (no installs). Everything is a safe no-op on other systems."""
import os
import sys
import time
import shutil
import threading
import subprocess

IS_WIN = sys.platform.startswith("win")

if IS_WIN:
    import ctypes
    import winsound
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    gdi32 = ctypes.windll.gdi32
    shell32 = ctypes.windll.shell32
    try:
        dwmapi = ctypes.windll.dwmapi
    except Exception:
        dwmapi = None

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass

    LONG_PTR = ctypes.c_ssize_t
    if hasattr(user32, "GetWindowLongPtrW"):
        _GetLong, _SetLong = user32.GetWindowLongPtrW, user32.SetWindowLongPtrW
    else:
        _GetLong, _SetLong = user32.GetWindowLongW, user32.SetWindowLongW
    _GetLong.restype = LONG_PTR
    _GetLong.argtypes = [wintypes.HWND, ctypes.c_int]
    _SetLong.restype = LONG_PTR
    _SetLong.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]

    user32.GetAncestor.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.UINT]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    kernel32.GetTickCount64.restype = ctypes.c_ulonglong

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                    ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT),
                                           ctypes.POINTER(wintypes.SIZE), wintypes.HDC,
                                           ctypes.POINTER(wintypes.POINT), wintypes.DWORD,
                                           ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]

    class _PowerStatus(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]

    class _MemStatus(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    class _FileTime(ctypes.Structure):
        _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x8
WS_EX_TRANSPARENT = 0x20
WS_EX_TOOLWINDOW = 0x80
WS_EX_APPWINDOW = 0x40000
WS_EX_LAYERED = 0x80000
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x2, 0x10, 0x40


# ------------------------------------------------------------------ layered windows
def toplevel_hwnd(tkwin):
    if not IS_WIN:
        return None
    return user32.GetAncestor(tkwin.winfo_id(), 2)  # GA_ROOT


def make_layered(hwnd, clickthrough=False):
    """Per-pixel-alpha, always-on-top, not in taskbar, never steals focus."""
    if not IS_WIN or not hwnd:
        return False
    ex = _GetLong(hwnd, GWL_EXSTYLE)
    ex |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST
    ex &= ~WS_EX_APPWINDOW
    if clickthrough:
        ex |= WS_EX_TRANSPARENT
    _SetLong(hwnd, GWL_EXSTYLE, ex)
    keep_on_top(hwnd)
    return True


def set_clickthrough(hwnd, on):
    if not IS_WIN or not hwnd:
        return
    ex = _GetLong(hwnd, GWL_EXSTYLE)
    ex = (ex | WS_EX_TRANSPARENT) if on else (ex & ~WS_EX_TRANSPARENT)
    _SetLong(hwnd, GWL_EXSTYLE, ex)


def keep_on_top(hwnd):
    if IS_WIN and hwnd:
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def move_window(hwnd, x, y):
    """Move without changing the stacking order (so decorations never jump above the pet)."""
    if IS_WIN and hwnd:
        user32.SetWindowPos(hwnd, None, int(x), int(y), 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | 0x4)  # SWP_NOZORDER


class LayeredPainter:
    """Pushes a premultiplied BGRA image onto a layered window with UpdateLayeredWindow."""

    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.size = None
        self.memdc = None
        self.bmp = None
        self.bits = None
        self.old = None

    def _alloc(self, w, h):
        self.free()
        screen = user32.GetDC(None)
        self.memdc = gdi32.CreateCompatibleDC(screen)
        user32.ReleaseDC(None, screen)
        bi = BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.biWidth, bi.biHeight = w, -h          # top-down
        bi.biPlanes, bi.biBitCount = 1, 32
        bits = ctypes.c_void_p()
        self.bmp = gdi32.CreateDIBSection(self.memdc, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0)
        self.bits = bits
        self.old = gdi32.SelectObject(self.memdc, self.bmp)
        self.size = (w, h)

    def paint(self, bgra_premul, w, h, x=None, y=None):
        if not IS_WIN:
            return
        if self.size != (w, h):
            self._alloc(w, h)
        ctypes.memmove(self.bits, bgra_premul, w * h * 4)
        blend = BLENDFUNCTION(0, 0, 255, 1)       # AC_SRC_OVER, AC_SRC_ALPHA
        sz = wintypes.SIZE(w, h)
        src = wintypes.POINT(0, 0)
        dst = ctypes.byref(wintypes.POINT(int(x), int(y))) if x is not None else None
        screen = user32.GetDC(None)
        ok = user32.UpdateLayeredWindow(self.hwnd, screen, dst, ctypes.byref(sz), self.memdc,
                                        ctypes.byref(src), 0, ctypes.byref(blend), 2)  # ULW_ALPHA
        user32.ReleaseDC(None, screen)
        if not ok:
            raise OSError("UpdateLayeredWindow failed")

    def free(self):
        if IS_WIN and self.memdc:
            gdi32.SelectObject(self.memdc, self.old)
            gdi32.DeleteObject(self.bmp)
            gdi32.DeleteDC(self.memdc)
        self.memdc = self.bmp = None
        self.size = None


# ------------------------------------------------------------------ desktop windows
_MY_PID = os.getpid()
_SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                 "Windows.UI.Core.CoreWindow", "#32768",
                 "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland",
                 "XamlExplorerHostIslandWindow", "ForegroundStaging"}


def _rect(hwnd):
    r = wintypes.RECT()
    if dwmapi is not None:
        if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0:
            return r.left, r.top, r.right, r.bottom
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def _cloaked(hwnd):
    if dwmapi is None:
        return False
    v = ctypes.c_int(0)
    dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(v), ctypes.sizeof(v))
    return v.value != 0


def visible_windows(limit=14):
    """Normal app windows, top of the z-order first: [(hwnd, (l, t, r, b), maximized)]."""
    if not IS_WIN:
        return []
    out = []
    buf = ctypes.create_unicode_buffer(256)
    pid = wintypes.DWORD()

    def cb(hwnd, _):
        if len(out) >= limit:
            return False
        try:
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            ex = _GetLong(hwnd, GWL_EXSTYLE)
            if ex & WS_EX_TOOLWINDOW and not ex & WS_EX_APPWINDOW:
                return True
            if user32.GetWindowTextLengthW(hwnd) == 0:
                return True
            user32.GetClassNameW(hwnd, buf, 256)
            if buf.value in _SKIP_CLASSES:
                return True
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == _MY_PID:
                return True
            if _cloaked(hwnd):
                return True
            l, t, r, b = _rect(hwnd)
            if r - l < 160 or b - t < 80:
                return True
            out.append((int(hwnd), (l, t, r, b), bool(user32.IsZoomed(hwnd))))
        except Exception:
            pass
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def window_rect(hwnd):
    """Visible rect of a window, or None if it is gone / minimised / maximised / hidden."""
    if not IS_WIN or not hwnd:
        return None
    try:
        if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) \
                or user32.IsZoomed(hwnd):
            return None
        return _rect(hwnd)
    except Exception:
        return None


def foreground_window():
    if not IS_WIN:
        return None
    h = user32.GetForegroundWindow()
    return int(h) if h else None


def foreground_is_fullscreen(screen_w, screen_h):
    """True when a game / video / slideshow covers the whole screen."""
    if not IS_WIN:
        return False
    h = user32.GetForegroundWindow()
    if not h:
        return False
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(h, buf, 64)
    if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
        return False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if pid.value == _MY_PID:
        return False
    r = wintypes.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return r.left <= 0 and r.top <= 0 and r.right >= screen_w and r.bottom >= screen_h


def work_area(root):
    if IS_WIN:
        r = wintypes.RECT()
        if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
            return r.left, r.top, r.right, r.bottom
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 48


def screen_size(root):
    if IS_WIN:
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    return root.winfo_screenwidth(), root.winfo_screenheight()


def cursor_pos():
    if IS_WIN:
        p = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y
    return 0, 0


# ------------------------------------------------------------------ system controls
VK = {"vol_up": 0xAF, "vol_down": 0xAE, "mute": 0xAD, "next": 0xB0, "prev": 0xB1,
      "play": 0xB3, "win": 0x5B, "d": 0x44}


def press_keys(*names):
    if not IS_WIN:
        return
    codes = [VK[n] for n in names]
    for c in codes:
        user32.keybd_event(c, 0, 1, 0)
    for c in reversed(codes):
        user32.keybd_event(c, 0, 1 | 2, 0)


def battery_info():
    if not IS_WIN:
        return None, False
    s = _PowerStatus()
    if not kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return None, False
    if s.BatteryLifePercent == 255 or s.BatteryFlag == 128:
        return None, s.ACLineStatus == 1
    return int(s.BatteryLifePercent), s.ACLineStatus == 1


def memory_info():
    if not IS_WIN:
        return 41, 6.6, 16.0
    m = _MemStatus()
    m.dwLength = ctypes.sizeof(_MemStatus)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return None
    total = m.ullTotalPhys / 1024 ** 3
    return int(m.dwMemoryLoad), (m.ullTotalPhys - m.ullAvailPhys) / 1024 ** 3, total


_cpu_last = [None]


def cpu_percent():
    if not IS_WIN:
        return 12.0
    i, k, u = _FileTime(), _FileTime(), _FileTime()
    if not kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
        return 0.0
    cur = tuple((f.hi << 32) | f.lo for f in (i, k, u))
    last, _cpu_last[0] = _cpu_last[0], cur
    if not last:
        return 0.0
    idle = cur[0] - last[0]
    total = (cur[1] - last[1]) + (cur[2] - last[2])
    return max(0.0, min(100.0, (total - idle) * 100.0 / total)) if total > 0 else 0.0


def uptime_seconds():
    if IS_WIN:
        return kernel32.GetTickCount64() / 1000.0
    try:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    except Exception:
        return 0.0


def disk_info():
    try:
        d = shutil.disk_usage("C:\\" if IS_WIN else "/")
        return d.used / 1024 ** 3, d.total / 1024 ** 3
    except Exception:
        return None


def run_hidden(args, **kw):
    flags = 0x08000000 if IS_WIN else 0
    return subprocess.run(args, creationflags=flags, timeout=20, **kw)


def powershell(cmd):
    try:
        return run_hidden(["powershell", "-NoProfile", "-Command", cmd],
                          capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


def get_brightness():
    if not IS_WIN:
        return None
    out = powershell("(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness).CurrentBrightness")
    try:
        return int(out.split()[0])
    except Exception:
        return None


def set_brightness(v):
    if IS_WIN:
        threading.Thread(target=powershell, daemon=True, args=(
            "(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,%d)"
            % int(v),)).start()


def lock_screen():
    if IS_WIN:
        user32.LockWorkStation()


def empty_recycle_bin():
    if IS_WIN:
        shell32.SHEmptyRecycleBinW(None, None, 0)   # Windows shows its own confirm box


def open_target(target):
    import webbrowser
    target = (target or "").strip()
    if target.lower().startswith(("http://", "https://", "www.")):
        webbrowser.open(target if "://" in target else "https://" + target)
    elif IS_WIN:
        os.startfile(os.path.expandvars(target))
    else:
        subprocess.Popen(["xdg-open", target])


def play_sound(kind="remind"):
    if not IS_WIN:
        return
    alias = {"done": "SystemExclamation", "remind": "SystemNotification", "pop": "SystemAsterisk"}.get(kind)

    def run():
        try:
            winsound.PlaySound(alias, winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:
            try:
                winsound.MessageBeep()
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


def play_wav(path):
    if IS_WIN:
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


def find_edge():
    cands = [shutil.which("msedge")]
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
    for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def startup_file():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                        "Start Menu", "Programs", "Startup", "DeskPet.vbs")


def set_startup(on, base, script, frozen):
    if not IS_WIN:
        return
    path = startup_file()
    if not on:
        if os.path.exists(path):
            os.remove(path)
        return
    if frozen:
        run = '"""%s"""' % sys.executable
    else:
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pyw):
            pyw = sys.executable
        run = '"""%s"" ""%s"""' % (pyw, script)
    text = ('Set s = CreateObject("WScript.Shell")\r\n'
            's.CurrentDirectory = "%s"\r\n'
            's.Run %s, 0, False\r\n') % (base, run)
    with open(path, "w", encoding="utf-16") as f:
        f.write(text)
