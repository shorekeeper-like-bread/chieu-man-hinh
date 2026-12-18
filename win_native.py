"""
win_native.py - Phần gọi thẳng Windows API (ctypes, không cần cài thêm gì):
  * Âm lượng riêng của từng tiến trình scrcpy (Windows Core Audio), không đụng âm lượng chung của laptop.
  * Tìm, đo, đưa cửa sổ scrcpy lên trước và gửi phím tắt cho nó.
"""
from __future__ import annotations

import ctypes
import winreg
from ctypes import POINTER, byref, c_float, c_int, c_uint32, c_void_p, wintypes
from typing import NamedTuple, Optional

user32 = ctypes.WinDLL("user32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
ole32 = ctypes.OleDLL("ole32")

NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW

# ----------------------------------------------------------------------------- khai báo kiểu
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, POINTER(wintypes.DWORD)]
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, c_int, c_int, c_int, c_int, wintypes.UINT]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
for _name in ("IsWindow", "IsWindowVisible", "IsIconic", "SetForegroundWindow"):
    getattr(user32, _name).argtypes = [wintypes.HWND]
for _name in ("GetClientRect", "GetWindowRect"):
    getattr(user32, _name).argtypes = [wintypes.HWND, POINTER(wintypes.RECT)]
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = c_void_p
user32.ReleaseDC.argtypes = [wintypes.HWND, c_void_p]
gdi32 = ctypes.WinDLL("gdi32")
gdi32.CreateCompatibleDC.argtypes = [c_void_p]
gdi32.CreateCompatibleDC.restype = c_void_p
gdi32.CreateCompatibleBitmap.argtypes = [c_void_p, c_int, c_int]
gdi32.CreateCompatibleBitmap.restype = c_void_p
gdi32.SelectObject.argtypes = [c_void_p, c_void_p]
gdi32.SelectObject.restype = c_void_p
gdi32.SetStretchBltMode.argtypes = [c_void_p, c_int]
gdi32.StretchBlt.argtypes = [c_void_p, c_int, c_int, c_int, c_int, c_void_p, c_int, c_int, c_int, c_int, wintypes.DWORD]
user32.PrintWindow.argtypes = [wintypes.HWND, c_void_p, wintypes.UINT]
gdi32.GetDIBits.argtypes = [c_void_p, c_void_p, wintypes.UINT, wintypes.UINT, c_void_p, c_void_p, wintypes.UINT]
gdi32.DeleteObject.argtypes = [c_void_p]
gdi32.DeleteDC.argtypes = [c_void_p]
user32.ClientToScreen.argtypes = [wintypes.HWND, POINTER(wintypes.POINT)]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, c_void_p, wintypes.DWORD]
dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, c_void_p, wintypes.DWORD]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, POINTER(MONITORINFO)]


class Rect(NamedTuple):
    x: int
    y: int
    w: int
    h: int

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def bottom(self) -> int:
        return self.y + self.h


def _rect(r: wintypes.RECT) -> Rect:
    return Rect(r.left, r.top, r.right - r.left, r.bottom - r.top)


# ----------------------------------------------------------------------------- hệ thống
def enable_dpi_awareness() -> None:
    """Để toạ độ của app trùng với điểm ảnh thật, giống cửa sổ scrcpy."""
    try:
        user32.SetProcessDpiAwarenessContext(c_void_p(-4))  # per-monitor v2
    except (AttributeError, OSError):
        user32.SetProcessDPIAware()


def system_uses_dark_theme() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def single_instance(name: str) -> bool:
    """True nếu đây là bản duy nhất đang chạy (giữ mutex tới khi thoát)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    single_instance.handle = kernel32.CreateMutexW(None, False, name)
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


# ----------------------------------------------------------------------------- cửa sổ
def root_hwnd(child: int) -> int:
    return user32.GetAncestor(child, 2) or child  # GA_ROOT


def find_window(pid: int) -> Optional[int]:
    """Cửa sổ hiển thị chính của một tiến trình."""
    found = []

    @WNDENUMPROC
    def cb(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            r = wintypes.RECT()
            user32.GetClientRect(hwnd, byref(r))
            if r.right > 50 and r.bottom > 50:
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def is_window(hwnd: int) -> bool:
    return bool(user32.IsWindow(hwnd))


def is_minimized(hwnd: int) -> bool:
    return bool(user32.IsIconic(hwnd))


def client_rect(hwnd: int) -> Rect:
    r, p = wintypes.RECT(), wintypes.POINT(0, 0)
    user32.GetClientRect(hwnd, byref(r))
    user32.ClientToScreen(hwnd, byref(p))
    return Rect(p.x, p.y, r.right, r.bottom)


def frame_rect(hwnd: int) -> Rect:
    """Khung nhìn thấy được (không tính viền bóng vô hình của Windows 11)."""
    r = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, byref(r), ctypes.sizeof(r)) != 0:
        user32.GetWindowRect(hwnd, byref(r))
    return _rect(r)


def monitor_rects(hwnd: int) -> tuple:
    """(toàn màn hình, vùng làm việc trừ taskbar) của màn hình chứa cửa sổ."""
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), byref(mi))
    return _rect(mi.rcMonitor), _rect(mi.rcWork)


def is_fullscreen(hwnd: int) -> bool:
    return is_window(hwnd) and not is_minimized(hwnd) and client_rect(hwnd) == monitor_rects(hwnd)[0]


def point_on_screen(x: int, y: int) -> bool:
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    return bool(user32.MonitorFromPoint(wintypes.POINT(x, y), 0))


def cursor_pos() -> tuple:
    p = wintypes.POINT()
    user32.GetCursorPos(byref(p))
    return p.x, p.y


def grab(x: int, y: int, w: int, h: int, size: tuple = None, hwnd: int = None) -> bytes:
    """Chụp một ô nhỏ trên màn hình laptop -> điểm ảnh BGRX, từng hàng từ trên xuống.

    size: thu về cỡ này. hwnd: chụp riêng cửa sổ đó dù có lớp khác che (chậm hơn), x y tính từ góc vùng hình của nó."""
    screen = src = user32.GetDC(None)
    if hwnd:
        full = client_rect(hwnd)
        src = gdi32.CreateCompatibleDC(screen)
        page = gdi32.CreateCompatibleBitmap(screen, full.w, full.h)
        page_old = gdi32.SelectObject(src, page)
        user32.PrintWindow(hwnd, src, 3)  # CLIENTONLY | RENDERFULLCONTENT
    cw, ch, w, h = w, h, *(size or (w, h))
    dc = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(dc, bmp)
    gdi32.SetStretchBltMode(dc, 4)  # HALFTONE: lấy trung bình khi thu nhỏ
    gdi32.StretchBlt(dc, 0, 0, w, h, src, x, y, cw, ch, 0x00CC0020)  # SRCCOPY
    gdi32.SelectObject(dc, old)
    if hwnd:
        gdi32.SelectObject(src, page_old)
        gdi32.DeleteObject(page)
        gdi32.DeleteDC(src)
    info = (c_uint32 * 10)(40, w, -h & 0xFFFFFFFF, 1 | 32 << 16)  # BITMAPINFOHEADER, 32 bit, hàng đầu ở trên
    out = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(dc, bmp, 0, h, out, info, 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, screen)
    return out.raw


def foreground_window() -> int:
    return user32.GetForegroundWindow() or 0


def raise_window(hwnd: int) -> None:
    """Đưa cửa sổ lên trên các cửa sổ khác mà không chuyển tiêu điểm bàn phím."""
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # NOSIZE | NOMOVE | NOACTIVATE


def no_ime(hwnd: int) -> None:
    """Tắt bộ gõ cho một cửa sổ, để phím bấm tới thẳng."""
    imm32 = ctypes.WinDLL("imm32")
    imm32.ImmAssociateContext.argtypes = [wintypes.HWND, wintypes.HANDLE]
    imm32.ImmAssociateContext(hwnd, None)


def close_window(hwnd: int) -> None:
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE


def click_through(hwnd: int) -> None:
    """Cửa sổ chỉ để nhìn: chuột đi xuyên qua, không nhận tiêu điểm."""
    style = user32.GetWindowLongPtrW(hwnd, -20)
    user32.SetWindowLongPtrW(hwnd, -20, style | 0x08000000 | 0x00080000 | 0x00000080 | 0x00000020)  # + LAYERED, TRANSPARENT


def make_tool_window(hwnd: int) -> None:
    """Thanh điều khiển: không cướp tiêu điểm bàn phím, không hiện trên taskbar."""
    style = user32.GetWindowLongPtrW(hwnd, -20)
    user32.SetWindowLongPtrW(hwnd, -20, style | 0x08000000 | 0x00000080)  # NOACTIVATE | TOOLWINDOW
    pref = c_int(2)  # bo góc kiểu Windows 11
    dwmapi.DwmSetWindowAttribute(hwnd, 33, byref(pref), ctypes.sizeof(pref))


def set_dark_titlebar(hwnd: int, dark: bool) -> None:
    v = c_int(1 if dark else 0)
    dwmapi.DwmSetWindowAttribute(hwnd, 20, byref(v), ctypes.sizeof(v))


def keep_on_screen(hwnd: int) -> None:
    """Đẩy cửa sổ vào trong vùng làm việc nếu nó bị tràn; giữ nguyên kích thước. Đang nằm gọn thì không đụng tới."""
    f, (_, work) = frame_rect(hwnd), monitor_rects(hwnd)
    dx = max(work.x, min(f.x, work.right - f.w)) - f.x
    dy = max(work.y, min(f.y, work.bottom - f.h)) - f.y
    if dx or dy:
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, byref(r))
        user32.SetWindowPos(hwnd, 0, r.left + dx, r.top + dy, 0, 0, 0x0001 | 0x0004 | 0x0010)  # NOSIZE|NOZORDER|NOACTIVATE


def place_above(hwnd: int, target: int, x: int, y: int) -> None:
    """Đặt hwnd tại (x, y), ngay trên cửa sổ target trong thứ tự chồng lớp, không kích hoạt."""
    flags = 0x0001 | 0x0010 | 0x0040  # NOSIZE | NOACTIVATE | SHOWWINDOW
    prev = user32.GetWindow(target, 3)  # GW_HWNDPREV
    if prev == hwnd:
        flags |= 0x0004  # NOZORDER: đã nằm đúng chỗ
    user32.SetWindowPos(hwnd, prev or 0, x, y, 0, 0, flags)


# ----------------------------------------------------------------------------- gửi phím tắt
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


VK_SHIFT, VK_LMENU = 0xA0, 0xA4


def send_shortcut(hwnd: int, key: str, shift: bool = False) -> bool:
    """Đưa cửa sổ scrcpy lên trước rồi bấm Alt trái + phím (phím tắt của scrcpy)."""
    user32.SetForegroundWindow(hwnd)
    if user32.GetForegroundWindow() != hwnd:
        return False  # không gửi nhầm phím sang cửa sổ khác
    keys = [VK_LMENU] + ([VK_SHIFT] if shift else []) + [ord(key.upper())]
    events = [(vk, 0) for vk in keys] + [(vk, 2) for vk in reversed(keys)]
    arr = (INPUT * len(events))()
    for i, (vk, flag) in enumerate(events):
        arr[i].type = 1
        arr[i].u.ki = KEYBDINPUT(vk, user32.MapVirtualKeyW(vk, 0), flag, 0, 0)
    return user32.SendInput(len(events), arr, ctypes.sizeof(INPUT)) == len(events)


# ----------------------------------------------------------------------------- Core Audio
class GUID(ctypes.Structure):
    _fields_ = [("data", ctypes.c_byte * 16)]

    def __init__(self, text: str = ""):
        super().__init__()
        if text:
            ole32.CLSIDFromString(ctypes.c_wchar_p("{" + text + "}"), byref(self))


CLSID_MMDeviceEnumerator = GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_IMMDeviceEnumerator = GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_IAudioSessionManager2 = GUID("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
IID_IAudioSessionControl2 = GUID("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")
IID_ISimpleAudioVolume = GUID("87CE5498-68D6-44E5-9215-6DA47EF883D8")


class ComPtr:
    """Con trỏ COM tối giản: gọi hàm theo số thứ tự trong vtable, tự Release."""

    def __init__(self, ptr: c_void_p):
        self.ptr = ptr

    def call(self, index: int, argtypes: tuple = (), *args) -> None:
        vtbl = ctypes.cast(self.ptr, POINTER(POINTER(c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *argtypes)(vtbl[index])(self.ptr, *args)

    def get(self, index: int, argtypes: tuple = (), *args) -> "ComPtr":
        out = c_void_p()
        self.call(index, (*argtypes, POINTER(c_void_p)), *args, byref(out))
        return ComPtr(out)

    def query(self, iid: GUID) -> "ComPtr":
        return self.get(0, (POINTER(GUID),), byref(iid))

    def count(self, index: int) -> int:
        n = c_int()
        self.call(index, (POINTER(c_int),), byref(n))
        return n.value

    def __del__(self):
        if self.ptr:
            try:
                vtbl = ctypes.cast(self.ptr, POINTER(POINTER(c_void_p))).contents
                ctypes.WINFUNCTYPE(c_uint32, c_void_p)(vtbl[2])(self.ptr)
            except Exception:
                pass
            self.ptr = None


def com_init() -> None:
    """Gọi một lần ở luồng sẽ chỉnh âm lượng."""
    try:
        ole32.CoInitializeEx(None, 0)
    except OSError:
        pass  # luồng đã khởi tạo COM


def _sessions():
    out = c_void_p()
    ole32.CoCreateInstance(byref(CLSID_MMDeviceEnumerator), None, 23, byref(IID_IMMDeviceEnumerator), byref(out))
    enum = ComPtr(out)
    devices = enum.get(3, (c_int, wintypes.DWORD), 0, 1)  # EnumAudioEndpoints(eRender, ACTIVE)
    for i in range(devices.count(3)):
        try:
            dev = devices.get(4, (wintypes.UINT,), i)
            mgr = dev.get(3, (POINTER(GUID), wintypes.DWORD, c_void_p), byref(IID_IAudioSessionManager2), 23, None)
            sessions = mgr.get(5)
            for j in range(sessions.count(3)):
                ctl = sessions.get(4, (c_int,), j).query(IID_IAudioSessionControl2)
                pid = wintypes.DWORD()
                ctl.call(14, (POINTER(wintypes.DWORD),), byref(pid))
                yield pid.value, ctl
        except OSError:
            continue  # thiết bị âm thanh vừa bị rút ra


def set_process_volume(pid: int, volume: float, muted: bool) -> bool:
    """Đặt âm lượng (0..1) cho riêng tiến trình pid. False nếu tiến trình chưa phát âm thanh."""
    done = False
    try:
        for session_pid, ctl in _sessions():
            if session_pid == pid:
                vol = ctl.query(IID_ISimpleAudioVolume)
                vol.call(3, (c_float, c_void_p), max(0.0, min(1.0, volume)), None)
                vol.call(5, (wintypes.BOOL, c_void_p), bool(muted), None)
                done = True
    except OSError:
        return False
    return done


def get_process_volume(pid: int) -> Optional[tuple]:
    try:
        for session_pid, ctl in _sessions():
            if session_pid == pid:
                vol, level, mute = ctl.query(IID_ISimpleAudioVolume), c_float(), wintypes.BOOL()
                vol.call(4, (POINTER(c_float),), byref(level))
                vol.call(6, (POINTER(wintypes.BOOL),), byref(mute))
                return round(level.value, 3), bool(mute.value)
    except OSError:
        pass
    return None
