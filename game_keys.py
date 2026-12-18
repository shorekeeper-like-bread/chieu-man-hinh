"""
game_keys.py - Biến phím và chuột trên laptop thành các ngón tay chạm trên máy Android (không có giao diện).

  TouchLink   gửi nhiều điểm chạm cùng lúc qua phần server của scrcpy (chỉ mở kênh điều khiển, không có hình/tiếng)
  Player      luồng đọc phím/chuột, đổi thành điểm chạm theo bố cục nút người dùng đã đặt

Một phím = một ngón tay: nhấn là chạm, thả là nhấc. Không có tự bắn, tự ngắm hay chuỗi thao tác ghi sẵn.

Bố cục là danh sách nút, toạ độ tính theo tỉ lệ màn hình (0..1):
  {"type": "tap",  "vk": 32, "x": .9, "y": .6, "name": "Nhảy"}
        "menu": true    bấm nút sẽ tự hiện con trỏ, bấm lại thì khoá chuột (balo, bản đồ)
        "eye": true     nút con mắt: giữ phím rồi rê chuột để nhìn quanh mà không đổi hướng chạy
        "icon": [...]   mẫu biểu tượng của nút lúc hiện lúc không (mở cửa, lên xe), "shots": số lần đã chụp.
                        Nhiều nút được chung một phím; bấm phím thì chạm nút đang thấy trên hình
        "car": true     chỉ dùng khi lái xe, thay cho nút cùng phím lúc đi bộ; được gán cả W A S D
  {"type": "move", "x": .16, "y": .72, "r": .08}          cần di chuyển W A S D, r tính theo cạnh ngang
  {"type": "look", "x": .62, "y": .45, "sens": 50}        rê chuột để xoay góc nhìn
  {"type": "zoom", "x": .28, "y": .67}                    nút "Điều chỉnh" của ống ngắm PUBG, để lăn chuột phóng to
"""
from __future__ import annotations

import collections
import ctypes
import math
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
VK_CAR = 0x76  # F7, đổi giữa nút đi bộ và nút lái xe
SENS_MIN, SENS_MAX = 1, 200  # 50: ngón tay trên hình đi đúng bằng quãng đường của chuột
LOOK_RANGE = 0.16, 0.28  # ngón xoay góc nhìn được kéo xa điểm giữa chừng này (tỉ lệ ngang, dọc)
AIM_HALF = 0.065         # nửa cạnh ô soi quanh nút Ngắm, theo chiều cao hình
AIM_N, AIM_MIN = 48, 8   # đo trên hình PUBG thật: đang ngắm 11..25 (đặt nút lệch 8 điểm vẫn vậy), nền hầu hết dưới 6
ZOOM = {"type": "zoom", "x": .282, "y": .669}
# Thanh ×3..×6 nằm ngay dưới nút "Điều chỉnh"; các số là tỉ lệ theo chiều cao hình, đo trên hình PUBG thật
KNOB_FIND = 0.06, 0.25   # tìm chấm trắng từ đâu đến đâu, tính từ nút
KNOB_MOVE = 0.075, 0.23  # kéo chấm được từ đâu đến đâu
KNOB_STEP = 0.024        # mỗi nấc lăn chuột; khoảng 6 nấc là hết thanh
EYE = {"type": "tap", "vk": 4, "x": .867, "y": .354, "name": "Nhìn quanh", "eye": True}
ICON_N = 24              # mẫu biểu tượng là ô 24x24
ICON_R = 0.025           # nửa cạnh ô cắt quanh nút, theo chiều cao hình
ICON_SAME = 0.5          # giống từ mức này là thấy. Đo trên hình PUBG thật: nút có thật 0.5..0.98, nền nhầm 1/6400
ICON_MIN = 5             # dưới mức này là nền phẳng, không có biểu tượng để lấy mẫu
PINCH = 0.04, 0.2        # hai ngón phóng to bản đồ cách con trỏ gần nhất, xa nhất (theo chiều cao hình)
W, A, S, D = 0x57, 0x41, 0x53, 0x44

VK_NAMES = {
    1: "Chuột trái", 2: "Chuột phải", 4: "Chuột giữa", 8: "Backspace", 9: "Tab",
    13: "Enter", 16: "Shift", 17: "Ctrl", 20: "Caps", 32: "Space", 33: "PgUp", 34: "PgDn", 35: "End", 36: "Home",
    37: "←", 38: "↑", 39: "→", 40: "↓", 45: "Insert", 46: "Delete", 186: ";", 187: "=", 188: ",", 189: "-",
    190: ".", 191: "/", 192: "`", 219: "[", 220: "\\", 221: "]", 222: "'",
}
RESERVED = {W, A, S, D, 18, 91, 92, 121, VK_ESC, VK_F8, VK_CURSOR, VK_LESS, VK_MORE, VK_CAR}  # WASD, Alt, Windows, F10 và phím của app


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


def tidy_sens(sens: float):
    """Giữ trong khoảng cho phép, một số lẻ. 5.0 -> 5 để hiện cho gọn."""
    sens = round(max(SENS_MIN, min(SENS_MAX, sens)), 1)
    return int(sens) if sens == int(sens) else sens


def step_sens(sens: float, step: int):
    """Tăng/giảm khoảng 10%; từ 10 trở xuống thì từng nửa số, vì ở đó lệch 1 đã là nhiều."""
    return tidy_sens(sens + step * (.5 if sens < 10 or sens == 10 and step < 0 else max(1, round(sens / 10))))


def sens_text(sens: float) -> str:
    return str(sens).replace(".", ",")


def allowed(vk: int, item: dict) -> bool:
    """Phím này có gán cho nút được không."""
    return vk not in RESERVED or bool(item.get("car")) and vk in (W, A, S, D)


def tidy_look(look: dict) -> None:
    """Giữ cả vùng xoay nằm trong hình. Sát mép thì ngón tay đụng mép, kéo chuột tiếp mà góc nhìn đứng yên."""
    for key, far in zip("xy", LOOK_RANGE):
        look[key] = round(max(far + .01, min(.99 - far, look[key])), 4)


def car_layout() -> list:
    """Nút lái xe ban đầu, theo bố cục lái xe "Cơ bản" của PUBG Mobile trên Xiaomi Pad. Máy khác thì kéo lại."""
    return [{"type": "tap", "vk": vk, "x": x, "y": y, "name": name, "car": True} for vk, x, y, name in (
        (W, .1545, .7078, "Ga"), (S, .1545, .8598, "Lùi"), (A, .7269, .8059, "Rẽ trái"), (D, .8422, .8059, "Rẽ phải"),
        (32, .8081, .4735, "Phanh"), (16, .1545, .5745, "Tăng tốc"), (70, .7413, .4902, "Xuống xe"), (82, .6438, .5108, "Nạp nhiên liệu"),
        (84, .7832, .6108, "Tự động"), (72, .9306, .8059, "Còi"), (81, .7544, .6951, "Chúi đầu xe"), (69, .8219, .6951, "Bốc đầu xe"),
        (67, .9162, .6951, "Nhảy xe đạp"))]


def default_layout(package: str) -> list:
    """Bố cục ban đầu, chỉ để có sẵn nút mà kéo về đúng chỗ. Vị trí thật tuỳ cài đặt trong game."""
    move = {"type": "move", "x": .16, "y": .72, "r": .07}
    if "pubg" not in package:
        return [move, {"type": "tap", "vk": 32, "x": .88, "y": .72, "name": ""}]
    taps = [(VK_LBUTTON, .85, .66, "Bắn"), (VK_RBUTTON, .94, .50, "Ngắm"), (32, .95, .70, "Nhảy"), (67, .85, .90, "Ngồi"),
            (90, .95, .90, "Nằm"), (82, .74, .92, "Nạp đạn"), (70, .66, .58, "Nhặt"), (9, .05, .93, "Balo"),
            (49, .44, .92, "Súng 1"), (50, .56, .92, "Súng 2"), (77, .93, .10, "Bản đồ")]
    return [move, {"type": "look", "x": .62, "y": .34, "sens": 50}, dict(ZOOM), dict(EYE)] + [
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


def icon_feature(px: bytes) -> list:
    """Ô ảnh BGRX 24x24 -> nét sáng của biểu tượng, đã bỏ bớt nền phía sau (nút trong game trong suốt)."""
    n, b = ICON_N, 3
    lum = [min(px[i:i + 3]) for i in range(0, n * n * 4, 4)]
    total = [[0] * (n + 1) for _ in range(n + 1)]  # tổng cộng dồn, để tính trung bình quanh mỗi điểm cho nhanh
    for j in range(n):
        row = 0
        for i in range(n):
            row += lum[j * n + i]
            total[j + 1][i + 1] = total[j][i + 1] + row
    out = []
    for j in range(n):
        top, low = max(0, j - b), min(n, j + b + 1)
        for i in range(n):
            left, right = max(0, i - b), min(n, i + b + 1)
            mean = (total[low][right] - total[top][right] - total[low][left] + total[top][left]) / ((low - top) * (right - left))
            out.append(max(-40, min(40, round(lum[j * n + i] - mean))))
    return out


def icon_strength(f: list) -> float:
    return (sum(v * v for v in f) / len(f)) ** .5


def likeness(a: list, b: list) -> float:
    """Hai mẫu giống nhau cỡ nào: 1 là y hệt, 0 là không liên quan."""
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    top = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return top / ((sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** .5 + 1e-6)


def add_shot(item: dict, f: list) -> None:
    """Gộp thêm một mẫu: nền mỗi lần mỗi khác nên mờ đi, nét biểu tượng còn lại."""
    n = item.get("shots", 0) if item.get("icon") else 0
    item["icon"] = [round((a * n + b) / (n + 1), 1) for a, b in zip(item["icon"], f)] if n else f
    item["shots"] = n + 1


def icon_box(item: dict, rect: win.Rect) -> tuple:
    """-> ô vuông quanh nút trên hình: x, y, cạnh, cạnh."""
    r = max(8, round(ICON_R * rect.h))
    return rect.x + round(item["x"] * rect.w) - r, rect.y + round(item["y"] * rect.h) - r, 2 * r, 2 * r


def _ring() -> list:
    """Các vòng tròn cần soi trong ô 48x48: mỗi hướng là (điểm trên vòng, điểm phía trong, điểm phía ngoài)."""
    way = [(math.cos(t * math.pi / 8), math.sin(t * math.pi / 8)) for t in range(16)]
    at = lambda r: [round(r * y) * AIM_N + round(r * x) for x, y in way]
    return [list(zip(at(r), at(r - 4), at(r + 4))) for r in range(9, 17)]


AIM_RINGS = _ring()


def aim_ring(px: bytes) -> int:
    """Ô ảnh BGRX 48x48 quanh nút Ngắm -> vòng vàng rõ cỡ nào. PUBG tô vàng nút này khi đang mở ống ngắm."""
    n = AIM_N
    yellow = [max(0, min(px[i + 1], px[i + 2]) - px[i]) for i in range(0, n * n * 4, 4)]
    best = 0
    for oy in range(-3, 4):  # nút có thể đặt lệch vài điểm
        for ox in range(-3, 4):
            o = (n // 2 + oy) * n + n // 2 + ox
            for ring in AIM_RINGS:
                # 10 trong 16 hướng phải vàng hơn cả bên trong lẫn bên ngoài vòng, để lá cây vàng không bị nhầm
                best = max(best, sorted(yellow[o + a] - max(yellow[o + b], yellow[o + c]) for a, b, c in ring)[6])
    return best


def find_knob(px: bytes, w: int, h: int, full: int):
    """Tìm chấm tròn trắng của thanh phóng to trong ô ảnh BGRX rộng w, cao h. full: chiều cao cả hình. -> hàng | None"""
    def lum(x, y):
        i = (y * w + x) * 4
        return min(px[i:i + 3])
    mid, near, side, run = w // 2, max(1, round(full * .006)), round(full * .021), 0
    for y in range(h + 1):
        if y < h and lum(mid - near, y) >= 200 and lum(mid + near, y) >= 200:
            run += 1
            continue
        if full * .016 <= run <= full * .036:  # trắng liền một đoạn vừa cỡ chấm, hai bên tối hơn
            row = y - 1 - run // 2
            if max(lum(mid - side, row), lum(mid + side, row)) < 170:
                return row
        run = 0
    return None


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
    ZOOM_FINGER, PINCH_FINGERS = 4, (5, 6)
    TICK = 0.004

    def __init__(self, link, layout: list, size: list, rect: win.Rect, hwnd: int):
        self.link, self.size, self.rect, self.hwnd = link, size, rect, hwnd
        self.move = next((i for i in layout if i["type"] == "move"), None)
        self.look = next((i for i in layout if i["type"] == "look"), None)
        self.taps = [i for i in layout if i["type"] == "tap" and i.get("vk")]
        self.car = False            # đang dùng nút lái xe
        self.seen_car = self.car_key = False  # luồng _watch thấy biểu tượng lái xe; phím F7 đang giữ
        self.want_car = None        # luồng _watch muốn đổi, luồng chơi làm
        self.eye = None             # ngón đang giữ nút con mắt
        self.scope = next((n for n, i in enumerate(self.taps) if i.get("name") == "Ngắm" or i["vk"] == VK_RBUTTON), None)
        self.scoped = False         # luồng _watch_aim thấy nút Ngắm đang vàng
        self._set_keys()
        self.free = not self.look   # True: con trỏ hiện, bấm trái để chạm đúng chỗ con trỏ
        self.fingers: dict = {}     # ngón đang chạm -> (x, y) theo điểm ảnh của máy
        self.since: dict = {}       # ngón -> lúc chạm xuống
        self.ignore: set = set()    # phím đang giữ từ trước khi bắt đầu
        self.toggled = self.adjusted = False
        self.opened: set = set()    # các nút balo, bản đồ đã làm con trỏ hiện ra
        self.moved_at = 0.0
        self.zoom = next((i for i in layout if i["type"] == "zoom"), None)
        self.wheel: collections.deque = collections.deque()  # số nấc lăn chuột, giao diện thêm vào
        self.turned_at = 0.0
        self._reset_zoom()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    # tách riêng để test thay được
    key_state = staticmethod(lambda vk: win.user32.GetAsyncKeyState(vk))
    cursor = staticmethod(win.cursor_pos)
    set_cursor = staticmethod(lambda x, y: win.user32.SetCursorPos(x, y))
    grab = staticmethod(win.grab)
    active = staticmethod(lambda hwnd: win.foreground_window() == hwnd)

    def prepare(self) -> None:
        keys = {i["vk"] for i in self.taps} | {W, A, S, D, VK_CURSOR, VK_LBUTTON, VK_ESC, VK_F8,
                                                VK_LESS, VK_MORE, VK_CAR}
        self.ignore = {vk for vk in keys if self.key_state(vk) & 0x8000}  # lần đọc này cũng xoá các lần bấm cũ
        self._center()

    def start(self) -> None:
        self.prepare()
        self.thread.start()
        if any(i.get("car") and i.get("icon") for i in self.taps):
            threading.Thread(target=self._watch, daemon=True).start()
        if self.look and self.scope is not None:
            threading.Thread(target=self._watch_aim, daemon=True).start()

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
            self.look["aim" if self.aiming else "sens"] = step_sens(self.sens, step)
        self.adjusted = bool(step)
        want, self.want_car = self.want_car, None
        if want is not None:
            self._switch_car(want)
        car_key = self._pressed(VK_CAR)[0]
        if car_key and not self.car_key:
            self._switch_car(not self.car)
        self.car_key = car_key
        if self.move_on:
            self._tick_move()
        for vk, group in list(self.keys.items()):
            held = next((f for f in group if f in self.fingers), None)
            if self.free and vk == VK_LBUTTON:  # đang hiện con trỏ: chuột trái dùng để chạm
                if held:
                    self._lift(held)
                continue
            down, tapped = self._pressed(vk)
            if (down or tapped) and not held:
                finger = self._choose(group)
                item = self.taps[finger - self.FIRST_TAP]
                self.since[finger] = now
                self._put(finger, item["x"] * self.size[0], item["y"] * self.size[1])
                if self.look and is_menu(item):
                    self._menu_key(finger)
                elif item.get("eye") and not self.free:
                    self._lift(self.LOOK_FINGER)
                    self.eye = finger
            elif not down and held and now - self.since[held] > 0.03:
                self._lift(held)  # giữ ít nhất 30 ms để game kịp nhận cú bấm nhanh
                if held == self.eye:
                    self.eye = None
        if self.free:
            self._tick_cursor()
        else:
            self._tick_look(now)
        turn = 0.0
        while self.wheel:
            turn += self.wheel.popleft()
        if self.free:
            self._tick_pinch(now, turn)
        elif self.zoom:
            self._tick_scope(now, turn)

    def release_all(self) -> None:
        for finger in list(self.fingers):
            self._lift(finger)

    # ---- độ nhạy
    @property
    def aiming(self) -> bool:
        """Đang ngắm: thấy nút Ngắm vàng, hoặc đang giữ phím Ngắm."""
        return self.scoped or self.scope is not None and self.FIRST_TAP + self.scope in self.fingers

    @property
    def sens(self) -> float:
        """Độ nhạy lúc này. Chưa đặt riêng cho lúc ngắm thì dùng chung một số."""
        return self.look.get("aim", self.look["sens"]) if self.aiming else self.look["sens"]

    def _watch_aim(self) -> None:
        """Luồng riêng: nhìn màu nút Ngắm, vì bấm một lần là mở, và game tự tắt ngắm khi nạp đạn, chạy."""
        item = self.taps[self.scope]
        while not self.stop.wait(.12):
            if self.free:
                self.scoped = False
                continue
            r, half = self.rect, round(AIM_HALF * self.rect.h)
            self.scoped = aim_ring(self.grab(r.x + round(item["x"] * r.w) - half, r.y + round(item["y"] * r.h) - half,
                                             2 * half, 2 * half, (AIM_N, AIM_N))) >= AIM_MIN

    # ---- nút đang dùng
    def _set_keys(self) -> None:
        """Phím -> các ngón có thể chạm. Khi lái xe, nút lái xe thay cho nút đi bộ cùng phím."""
        car = {i["vk"] for i in self.taps if i.get("car")} if self.car else set()
        self.keys: dict = {}
        for n, item in enumerate(self.taps):
            if item.get("car") if item["vk"] in car else not item.get("car"):
                self.keys.setdefault(item["vk"], []).append(self.FIRST_TAP + n)
        self.move_on = bool(self.move) and not car & {W, A, S, D}

    def _switch_car(self, on: bool) -> None:
        if on == self.car or not any(i.get("car") for i in self.taps):
            return
        self.car = on
        for finger in [f for f in self.fingers if f >= self.FIRST_TAP or f == self.MOVE_FINGER]:
            self._lift(finger)
        self.eye = None
        # phím đang giữ (nhất là F vừa bấm để lên xe) không được thành cú bấm của nút mới; W A S D thì cho đi tiếp
        self.ignore |= {i["vk"] for i in self.taps if i["vk"] not in (W, A, S, D) and self.key_state(i["vk"]) & 0x8000}
        self._set_keys()

    def _score(self, item: dict) -> float:
        """Biểu tượng của nút đang hiện trên hình rõ cỡ nào."""
        return likeness(item["icon"], icon_feature(self.grab(*icon_box(item, self.rect), (ICON_N, ICON_N))))

    def _choose(self, group: list) -> int:
        """Nhiều nút chung một phím: lấy nút đang thấy rõ nhất, không thấy nút nào thì lấy nút luôn hiện."""
        if len(group) == 1:
            return group[0]
        item = lambda f: self.taps[f - self.FIRST_TAP]
        scores = {f: self._score(item(f)) for f in group if item(f).get("icon")}
        best = max(scores, key=scores.get, default=None)
        if best and scores[best] >= ICON_SAME:
            return best
        return next((f for f in group if f not in scores), best)

    def _watch(self) -> None:
        """Luồng riêng: thấy biểu tượng của một nút lái xe thì chuyển sang nút lái xe, mất hẳn thì về nút đi bộ."""
        icons = [i for i in self.taps if i.get("car") and i.get("icon")]
        missed = 0
        while not self.stop.wait(.3):
            if self.free:
                continue  # đang mở balo, bản đồ: nút trong game bị che
            seen = any(self._score(i) >= ICON_SAME for i in icons)
            missed = 0 if seen else missed + 1
            if seen or missed >= 3:
                self._car_seen(seen)

    def _car_seen(self, seen: bool) -> None:
        if seen != self.seen_car:  # chỉ khi vừa đổi, để phím F7 vẫn sửa tay được
            self.seen_car = seen
            self.want_car = seen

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
        if self.eye:
            self._lift(self.eye)
            self.ignore.add(self.taps[self.eye - self.FIRST_TAP]["vk"])
            self.eye = None
        self._lift(self.LOOK_FINGER)
        self._lift(self.CURSOR_FINGER)
        self._reset_zoom()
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
        k = self.size[0] / max(1, self.rect.w) * self.sens / 50
        home = self.look["x"] * self.size[0], self.look["y"] * self.size[1]
        at = self.fingers.get(self.LOOK_FINGER)
        if not (dx or dy):
            if at and now - self.moved_at > 0.2:
                self._lift(self.LOOK_FINGER)
            return
        if self.eye:  # giữ nút con mắt: kéo chính ngón đó, hướng chạy giữ nguyên
            at = self.fingers[self.eye]
            if now > self.since[self.eye]:
                self._center()
                self._put(self.eye, max(0, min(self.size[0] - 1, at[0] + dx * k)), max(0, min(self.size[1] - 1, at[1] + dy * k)))
            return
        self.moved_at = now
        if not at:
            return self._put(self.LOOK_FINGER, *home)  # đặt ngón xuống trước, lượt sau mới kéo (chưa trả con trỏ)
        self._center()
        x, y = at[0] + dx * k, at[1] + dy * k
        self._put(self.LOOK_FINGER, x, y)
        if abs(x - home[0]) > LOOK_RANGE[0] * self.size[0] or abs(y - home[1]) > LOOK_RANGE[1] * self.size[1]:
            self._lift(self.LOOK_FINGER)  # hết chỗ kéo: nhấc lên, đặt lại giữa vùng

    def _tick_cursor(self) -> None:
        down, tapped = self._pressed(VK_LBUTTON)
        if not (down or tapped):
            return self._lift(self.CURSOR_FINGER)
        at = self._cursor_at()
        if self.fingers.get(self.CURSOR_FINGER) != at:
            self._put(self.CURSOR_FINGER, *at)

    # ---- lăn chuột
    def _reset_zoom(self) -> None:
        for finger in (self.ZOOM_FINGER, *self.PINCH_FINGERS):
            self._lift(finger)
        self.pinch = None      # [x, y, khoảng cách hiện tại, khoảng cách cần tới]
        self.knob = None       # chỗ cần kéo chấm trắng tới, None: chưa cầm chấm
        self.turns = 0.0       # số nấc còn chờ vì thanh phóng to chưa mở xong
        self.opening = None    # lúc bấm nút "Điều chỉnh"
        self.look_at = 0.0

    def _tick_pinch(self, now: float, turn: float) -> None:
        """Đang hiện con trỏ: chụm, mở hai ngón ngay tại con trỏ để phóng to bản đồ."""
        low, high = (k * self.size[1] for k in PINCH)
        opened = {self.taps[f - self.FIRST_TAP].get("name") for f in self.opened}
        if turn and opened != {"Balo"} and self.CURSOR_FINGER not in self.fingers:  # trong balo, hai ngón sẽ kéo nhầm đồ
            if not self.pinch:
                x, y = self._cursor_at()
                if not (0 <= x < self.size[0] and 0 <= y < self.size[1]):
                    return  # con trỏ ở viền đen hoặc ngoài cửa sổ
                gap = low if turn > 0 else high
                self.pinch = [x, max(high, min(self.size[1] - high, y)), gap, gap]
            self.pinch[3] = max(low, min(high, self.pinch[3] * 1.25 ** turn))
            self.turned_at = now
        if not self.pinch:
            return
        x, y, gap, want = self.pinch
        if self.CURSOR_FINGER in self.fingers or gap == want and (want in (low, high) or now - self.turned_at > .15):
            for finger in self.PINCH_FINGERS:
                self._lift(finger)
            self.pinch = None
            return
        if self.PINCH_FINGERS[0] in self.fingers:  # lượt đầu chỉ đặt hai ngón xuống, lượt sau mới kéo
            if gap == want:
                return
            gap = self.pinch[2] = self._ease(gap, want)
        self._put(self.PINCH_FINGERS[0], x, y - gap)
        self._put(self.PINCH_FINGERS[1], x, y + gap)

    def _tick_scope(self, now: float, turn: float) -> None:
        """Đang khoá chuột: mở thanh phóng to của ống ngắm nếu chưa mở, rồi kéo chấm trắng."""
        finger, x = self.ZOOM_FINGER, self.zoom["x"] * self.size[0]
        button = self.zoom["y"] * self.size[1]
        self.turns += turn
        at = self.fingers.get(finger)
        if self.knob is not None:
            if self.turns:
                low, high = (button + k * self.size[1] for k in KNOB_MOVE)
                self.knob = max(low, min(high, self.knob - self.turns * KNOB_STEP * self.size[1]))
                self.turns, self.turned_at = 0.0, now
            if at[1] != self.knob:
                self._put(finger, x, self._ease(at[1], self.knob))
            elif now - self.turned_at > .25:
                self._lift(finger)
                self.knob = None
        elif at:
            if now - self.opening > .04:
                self._lift(finger)
        elif self.turns and now >= self.look_at:
            self.look_at = now + .02
            y = self._find_knob()
            if y is not None:
                self._put(finger, x, y)
                self.knob, self.opening = y, None
            elif self.opening is None:
                self._put(finger, x, button)
                self.opening = now
            elif now - self.opening > .5:  # không ngắm, hoặc ống ngắm này không chỉnh được
                self.turns, self.opening = 0.0, None

    def _find_knob(self):
        """-> vị trí dọc của chấm trắng trên máy, None nếu thanh phóng to chưa mở."""
        full = self.rect.h
        half = round(full * .024)
        top = round((self.zoom["y"] + KNOB_FIND[0]) * full)
        w, h = 2 * half + 1, min(round((KNOB_FIND[1] - KNOB_FIND[0]) * full), full - top)
        if h <= 0:
            return None
        px = self.grab(self.rect.x + round(self.zoom["x"] * self.rect.w) - half, self.rect.y + top, w, h)
        row = find_knob(px, w, h, full)
        return None if row is None else (top + row) / full * self.size[1]

    @staticmethod
    def _ease(at: float, to: float) -> float:
        return to if abs(to - at) < 2 else at + (to - at) * .35

    def _cursor_at(self) -> tuple:
        mx, my = self.cursor()
        return ((mx - self.rect.x) / max(1, self.rect.w) * self.size[0],
                (my - self.rect.y) / max(1, self.rect.h) * self.size[1])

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

