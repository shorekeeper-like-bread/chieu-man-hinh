"""
game_keys.py - Biến phím và chuột trên laptop thành các ngón tay chạm trên máy Android (không có giao diện).

  TouchLink   gửi nhiều điểm chạm cùng lúc qua phần server của scrcpy (chỉ mở kênh điều khiển, không có hình/tiếng)
  Player      luồng đọc phím/chuột, đổi thành điểm chạm theo bố cục nút người dùng đã đặt

Một phím = một ngón tay: nhấn là chạm, thả là nhấc. Không có tự bắn, tự ngắm hay chuỗi thao tác ghi sẵn.

Bố cục là danh sách nút, toạ độ tính theo tỉ lệ màn hình (0..1):
  {"type": "tap",  "vk": 32, "x": .9, "y": .6, "name": "Nhảy"}
        thêm "menu": true thì bấm nút sẽ tự hiện con trỏ, bấm lại thì khoá chuột (balo, bản đồ)
  {"type": "move", "x": .16, "y": .72, "r": .08}          cần di chuyển W A S D, r tính theo cạnh ngang
  {"type": "look", "x": .62, "y": .45, "sens": 50}        rê chuột để xoay góc nhìn
"""
from __future__ import annotations

import ctypes
import random
import re
import socket
import struct
import subprocess
import threading
import time
from pathlib import Path

import win_native as win

DOWN, UP, MOVE = 0, 1, 2
REMOTE_JAR = "/data/local/tmp/chieu-man-hinh-server.jar"
FOCUS = "dumpsys window | grep -E 'mDisplayId=|mCurrentFocus=|cur=[0-9]'"
VK_LBUTTON, VK_RBUTTON, VK_ESC, VK_F8, VK_CURSOR = 1, 2, 27, 0x77, 17  # VK_CURSOR: Ctrl, khoá/thả chuột
VK_LESS, VK_MORE = 189, 187  # phím - và =, chỉnh độ nhạy chuột trong lúc chơi
SENS_MIN, SENS_MAX = 2, 200  # 50: ngón tay trên hình đi đúng bằng quãng đường của chuột
LOOK_RANGE = 0.16, 0.28  # ngón xoay góc nhìn được kéo xa điểm giữa chừng này (tỉ lệ ngang, dọc)
W, A, S, D = 0x57, 0x41, 0x53, 0x44

VK_NAMES = {
    1: "Chuột trái", 2: "Chuột phải", 4: "Chuột giữa", 8: "Backspace", 9: "Tab",
    13: "Enter", 16: "Shift", 17: "Ctrl", 20: "Caps", 32: "Space", 33: "PgUp", 34: "PgDn", 35: "End", 36: "Home",
    37: "←", 38: "↑", 39: "→", 40: "↓", 45: "Insert", 46: "Delete", 186: ";", 187: "=", 188: ",", 189: "-",
    190: ".", 191: "/", 192: "`", 219: "[", 220: "\\", 221: "]", 222: "'",
}
RESERVED = {W, A, S, D, 18, 91, 92, 121, VK_ESC, VK_F8, VK_CURSOR, VK_LESS, VK_MORE}  # WASD, Alt, Windows, F10 và phím của app


def key_name(vk: int) -> str:
    if vk in VK_NAMES:
        return VK_NAMES[vk]
    if 0x30 <= vk <= 0x5A:
        return chr(vk)
    if 0x60 <= vk <= 0x69:
        return f"Num {vk - 0x60}"
    return f"F{vk - 0x6F}" if 0x70 <= vk <= 0x7B else f"Phím {vk}"


def is_menu(item: dict) -> bool:
    return item.get("menu", item.get("name") in ("Balo", "Bản đồ"))


def step_sens(sens: int, step: int) -> int:
    """Tăng/giảm khoảng 10% để mức thấp vẫn chỉnh được từng chút."""
    return max(SENS_MIN, min(SENS_MAX, sens + step * max(1, round(sens / 10))))


def default_layout(package: str) -> list:
    """Bố cục ban đầu, chỉ để có sẵn nút mà kéo về đúng chỗ. Vị trí thật tuỳ cài đặt trong game."""
    move = {"type": "move", "x": .16, "y": .72, "r": .07}
    if "pubg" not in package:
        return [move, {"type": "tap", "vk": 32, "x": .88, "y": .72, "name": ""}]
    taps = [(VK_LBUTTON, .85, .66, "Bắn"), (VK_RBUTTON, .94, .50, "Ngắm"), (32, .95, .70, "Nhảy"), (67, .85, .90, "Ngồi"),
            (90, .95, .90, "Nằm"), (82, .74, .92, "Nạp đạn"), (70, .66, .58, "Nhặt"), (9, .05, .93, "Balo"),
            (49, .44, .92, "Súng 1"), (50, .56, .92, "Súng 2"), (77, .93, .10, "Bản đồ")]
    return [move, {"type": "look", "x": .62, "y": .34, "sens": 50}] + [
        {"type": "tap", "vk": vk, "x": x, "y": y, "name": name} for vk, x, y, name in taps]


def fit(rect: win.Rect, size) -> win.Rect:
    """Phần thật sự có hình trong cửa sổ chiếu: scrcpy giữ tỉ lệ và để viền đen hai bên khi toàn màn hình."""
    if not size:
        return rect
    w = round(min(rect.w, rect.h * size[0] / size[1]))
    h = round(min(rect.h, rect.w * size[1] / size[0]))
    if rect.w - w <= 2 and rect.h - h <= 2:  # lệch do làm tròn, không phải viền
        return rect
    return win.Rect(rect.x + (rect.w - w) // 2, rect.y + (rect.h - h) // 2, w, h)


def parse_focus(out: str) -> tuple:
    """-> (tên gói ứng dụng đang mở, [rộng, cao] theo chiều xoay hiện tại)."""
    main = re.search(r"mDisplayId=0\b(.*?)(?=mDisplayId=|\Z)", out, re.S)  # scrcpy tạo thêm màn hình phụ, bỏ qua
    out = main[1] if main else ""
    pkgs = re.findall(r"mCurrentFocus=Window\{\S+ \S+ ([\w.]+)/", out)
    cur = re.search(r"cur=(\d+)x(\d+)", out)
    return (pkgs[-1] if pkgs else ""), ([int(cur[1]), int(cur[2])] if cur else None)


# ----------------------------------------------------------------------------- gửi điểm chạm
class TouchLink:
    def __init__(self, tools, adb, serial: str, log=lambda line: None):
        self.tools, self.adb, self.serial, self.log = tools, adb, serial, log
        self.sock = self.proc = None
        self.denied = False  # Xiaomi chưa bật "Gỡ lỗi USB (Cài đặt bảo mật)"

    def open(self) -> bool:
        jar = Path(self.tools.scrcpy).with_name("scrcpy-server")
        out = subprocess.run([self.tools.scrcpy, "--version"], capture_output=True, text=True, errors="replace",
                             creationflags=win.NO_WINDOW).stdout
        version = re.search(r"scrcpy (\d[\w.]*)", out)
        if not version or self.adb.run("push", str(jar), REMOTE_JAR, serial=self.serial, timeout=30)[0] != 0:
            self.log("không chép được scrcpy-server")
            return False
        scid = f"{random.getrandbits(31):08x}"
        code, port = self.adb.run("forward", "tcp:0", f"localabstract:scrcpy_{scid}", serial=self.serial)
        if code != 0 or not port.isdigit():
            self.log(f"forward: {port}")
            return False
        try:
            self.proc = subprocess.Popen(
                [self.tools.adb, "-s", self.serial, "shell", f"CLASSPATH={REMOTE_JAR}", "app_process", "/",
                 "com.genymobile.scrcpy.Server", version[1], f"scid={scid}", "log_level=info", "video=false",
                 "audio=false", "control=true", "tunnel_forward=true", "cleanup=false", "power_on=false",
                 "clipboard_autosync=false", "send_device_meta=false"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", creationflags=win.NO_WINDOW)
            threading.Thread(target=self._read, daemon=True).start()
            self.sock = self._connect(int(port))
        finally:
            self.adb.run("forward", "--remove", f"tcp:{port}", serial=self.serial)
        if not self.sock:
            self.close()
        return bool(self.sock)

    def _connect(self, port: int):
        end = time.time() + 8
        while time.time() < end and self.proc.poll() is None:
            s = None
            try:
                s = socket.create_connection(("127.0.0.1", port), 2)
                if s.recv(1):  # server gửi 1 byte khi đã sẵn sàng; adb tự đóng nếu server chưa mở cổng
                    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    return s
            except OSError:
                pass
            if s:
                s.close()
            time.sleep(0.1)
        return None

    def _read(self) -> None:
        for line in self.proc.stdout:
            self.log(line.rstrip())
            if "inject_events" in line.lower():
                self.denied = True

    @property
    def alive(self) -> bool:
        return bool(self.sock) and self.proc.poll() is None

    def touch(self, action: int, finger: int, x: float, y: float, size: list) -> None:
        pressure = 0 if action == UP else 0xFFFF
        x, y = max(0, min(size[0] - 1, int(x))), max(0, min(size[1] - 1, int(y)))
        self.sock.sendall(struct.pack(">BBqiiHHHii", 2, action, finger, x, y, size[0], size[1], pressure, 0, 0))

    def close(self) -> None:
        if self.sock:
            self.sock.close()
            self.sock = None
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.wait(1)  # server tự thoát khi kênh điều khiển đóng
            except subprocess.TimeoutExpired:
                self.proc.terminate()


# ----------------------------------------------------------------------------- phím + chuột -> điểm chạm
class Player:
    """Chạy khi cửa sổ `hwnd` (lớp phủ trên hình game) đang được chọn. Chuyển sang cửa sổ khác là tự dừng."""
    MOVE_FINGER, LOOK_FINGER, CURSOR_FINGER, FIRST_TAP = 1, 2, 3, 10
    TICK = 0.004

    def __init__(self, link, layout: list, size: list, rect: win.Rect, hwnd: int):
        self.link, self.size, self.rect, self.hwnd = link, size, rect, hwnd
        self.move = next((i for i in layout if i["type"] == "move"), None)
        self.look = next((i for i in layout if i["type"] == "look"), None)
        self.taps = [i for i in layout if i["type"] == "tap" and i.get("vk")]
        self.free = not self.look   # True: con trỏ hiện, bấm trái để chạm đúng chỗ con trỏ
        self.fingers: dict = {}     # ngón đang chạm -> (x, y) theo điểm ảnh của máy
        self.since: dict = {}       # ngón -> lúc chạm xuống
        self.ignore: set = set()    # phím đang giữ từ trước khi bắt đầu
        self.toggled = self.adjusted = False
        self.opened: set = set()    # các nút balo, bản đồ đã làm con trỏ hiện ra
        self.moved_at = 0.0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    # tách riêng để test thay được
    key_state = staticmethod(lambda vk: win.user32.GetAsyncKeyState(vk))
    cursor = staticmethod(win.cursor_pos)
    set_cursor = staticmethod(lambda x, y: win.user32.SetCursorPos(x, y))
    active = staticmethod(lambda hwnd: win.foreground_window() == hwnd)

    def prepare(self) -> None:
        keys = {i["vk"] for i in self.taps} | {W, A, S, D, VK_CURSOR, VK_LBUTTON, VK_ESC, VK_F8,
                                                VK_LESS, VK_MORE}
        self.ignore = {vk for vk in keys if self.key_state(vk) & 0x8000}  # lần đọc này cũng xoá các lần bấm cũ
        self._center()

    def start(self) -> None:
        self.prepare()
        self.thread.start()

    def _run(self) -> None:
        ctypes.windll.winmm.timeBeginPeriod(1)
        try:
            while not self.stop.is_set() and self.active(self.hwnd):
                self.tick(time.perf_counter())
                time.sleep(self.TICK)
        except OSError:
            pass  # mất kết nối với máy
        finally:
            try:
                self.release_all()
            except OSError:
                pass
            ctypes.windll.winmm.timeEndPeriod(1)
            self.stop.set()

    def tick(self, now: float) -> None:
        if self._pressed(VK_F8)[0] or self._pressed(VK_ESC)[0]:
            return self.stop.set()
        toggle = self._pressed(VK_CURSOR)[0]
        if toggle and not self.toggled and self.look:
            self._show_cursor(not self.free)
        self.toggled = toggle
        step = any(self._pressed(VK_MORE)) - any(self._pressed(VK_LESS))
        if step and not self.adjusted and self.look:
            self.look["sens"] = step_sens(self.look["sens"], step)
        self.adjusted = bool(step)
        if self.move:
            self._tick_move()
        for n, item in enumerate(self.taps):
            finger = self.FIRST_TAP + n
            if self.free and item["vk"] == VK_LBUTTON:  # đang hiện con trỏ: chuột trái dùng để chạm
                self._lift(finger)
                continue
            down, tapped = self._pressed(item["vk"])
            if (down or tapped) and finger not in self.fingers:
                self.since[finger] = now
                self._put(finger, item["x"] * self.size[0], item["y"] * self.size[1])
                if self.look and is_menu(item):
                    self._menu_key(finger)
            elif not down and finger in self.fingers and now - self.since[finger] > 0.03:
                self._lift(finger)  # giữ ít nhất 30 ms để game kịp nhận cú bấm nhanh
        if self.free:
            self._tick_cursor()
        else:
            self._tick_look(now)

    def release_all(self) -> None:
        for finger in list(self.fingers):
            self._lift(finger)

    # ---- từng phần
    def _menu_key(self, finger: int) -> None:
        if not self.free:
            self._show_cursor(True)
            self.opened.add(finger)
        elif finger in self.opened:
            self._show_cursor(False)
        elif self.opened:
            self.opened.add(finger)  # đang mở balo mà bấm bản đồ: vẫn cần con trỏ
        # còn lại: người chơi tự bấm Ctrl để hiện con trỏ thì để yên

    def _show_cursor(self, free: bool) -> None:
        self.free = free
        self.opened.clear()
        self._lift(self.LOOK_FINGER)
        self._lift(self.CURSOR_FINGER)
        if self.key_state(VK_LBUTTON) & 0x8000:
            self.ignore.add(VK_LBUTTON)  # đang bắn hoặc đang kéo đồ: không để cú giữ đó biến thành việc kia
        self._center()

    def _pressed(self, vk: int) -> tuple:
        """-> (đang giữ, có bấm kể từ lần đọc trước)"""
        state = self.key_state(vk)
        if vk in self.ignore:
            if not state & 0x8000:
                self.ignore.discard(vk)
            return False, False
        return bool(state & 0x8000), bool(state & 1)

    def _tick_move(self) -> None:
        held = {vk: self._pressed(vk)[0] for vk in (W, A, S, D)}
        dx, dy = held[D] - held[A], held[S] - held[W]
        if not (dx or dy):
            return self._lift(self.MOVE_FINGER)
        r = self.move["r"] * self.size[0] / (1.414 if dx and dy else 1)
        cx, cy = self.move["x"] * self.size[0], self.move["y"] * self.size[1]
        at = self.fingers.get(self.MOVE_FINGER)
        if not at:
            return self._put(self.MOVE_FINGER, cx, cy)
        # kéo dần ra mép như ngón tay thật, nhiều game bỏ qua cú nhảy tức thì
        tx, ty = cx + dx * r, cy + dy * r
        step = (at[0] + (tx - at[0]) * 0.35, at[1] + (ty - at[1]) * 0.35)
        if abs(tx - at[0]) + abs(ty - at[1]) < 2:
            step = (tx, ty)
        if step != at:
            self._put(self.MOVE_FINGER, *step)

    def _tick_look(self, now: float) -> None:
        mx, my = self.cursor()
        dx, dy = mx - self._mid[0], my - self._mid[1]
        home = self.look["x"] * self.size[0], self.look["y"] * self.size[1]
        at = self.fingers.get(self.LOOK_FINGER)
        if not (dx or dy):
            if at and now - self.moved_at > 0.2:
                self._lift(self.LOOK_FINGER)
            return
        self.moved_at = now
        if not at:
            return self._put(self.LOOK_FINGER, *home)  # đặt ngón xuống trước, lượt sau mới kéo (chưa trả con trỏ)
        self._center()
        k = self.size[0] / max(1, self.rect.w) * self.look["sens"] / 50
        x, y = at[0] + dx * k, at[1] + dy * k
        self._put(self.LOOK_FINGER, x, y)
        if abs(x - home[0]) > LOOK_RANGE[0] * self.size[0] or abs(y - home[1]) > LOOK_RANGE[1] * self.size[1]:
            self._lift(self.LOOK_FINGER)  # hết chỗ kéo: nhấc lên, đặt lại giữa vùng

    def _tick_cursor(self) -> None:
        down, tapped = self._pressed(VK_LBUTTON)
        if not (down or tapped):
            return self._lift(self.CURSOR_FINGER)
        mx, my = self.cursor()
        x = (mx - self.rect.x) / max(1, self.rect.w) * self.size[0]
        y = (my - self.rect.y) / max(1, self.rect.h) * self.size[1]
        if self.fingers.get(self.CURSOR_FINGER) != (x, y):
            self._put(self.CURSOR_FINGER, x, y)

    def _center(self) -> None:
        self._mid = self.rect.x + self.rect.w // 2, self.rect.y + self.rect.h // 2
        if not self.free:
            self.set_cursor(*self._mid)

    def _put(self, finger: int, x: float, y: float) -> None:
        self.link.touch(MOVE if finger in self.fingers else DOWN, finger, x, y, self.size)
        self.fingers[finger] = (x, y)

    def _lift(self, finger: int) -> None:
        at = self.fingers.pop(finger, None)
        if at:
            self.link.touch(UP, finger, *at, self.size)

