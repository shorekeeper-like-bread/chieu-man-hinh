"""
mirror_engine.py - Phần xử lý của app chiếu màn hình (không có giao diện).

  Store    đọc/ghi mirror_config.json: thông tin, âm lượng, vị trí cửa sổ... của từng thiết bị
  Dev      một thiết bị trên giao diện (điện thoại / máy tính bảng) và trạng thái hiện tại
  Engine   quét thiết bị, kết nối USB/Wi-Fi, mở scrcpy, theo dõi cửa sổ và giữ âm lượng

Mọi việc chậm chạy ở luồng nền. Giao diện chỉ đọc các trường của Dev và vẽ lại khi dev.rev thay đổi.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

import s25_mirror as core
import win_native as win

CONFIG_FILE = core.APP_DIR / "mirror_config.json"
LOG_DIR = core.APP_DIR / "logs"

# Trạng thái của một thiết bị
OFF, CONNECTING, READY, STARTING, MIRRORING = "off", "connecting", "ready", "starting", "mirroring"

# Chất lượng: (cạnh dài tối đa, 0 = đúng độ phân giải của máy; bit-rate USB; bit-rate Wi-Fi)
QUALITY = {
    "native":   (0, "32M", "16M"),
    "balanced": (1920, "12M", "8M"),
    "smooth":   (1280, "6M", "4M"),
}
XIAOMI = ("xiaomi", "redmi", "poco")
# Vỏ máy khoảng 45 độ là HyperOS ghi thermal_limit_refresh_rate=60, màn hình tụt từ 120 xuống 60 Hz. Script này nằm và chạy ngay
# trên máy: nghe nhật ký, vừa thấy ghi là trả về 0 (đo được 34 ms). Rút cáp, không chiếu vẫn chạy. Máy khởi động lại, hoặc adb
# trên máy khởi động lại, thì mất nên mỗi lần nối app lại bật. Chỉ bỏ giới hạn tần số màn hình; hạ xung chip, giảm sạc,
# tắt máy khi quá nóng vẫn còn.
HOLD_OFF = """P=/data/local/tmp/chieu-man-hinh-giu-hz
for p in $(pgrep -f 'giu-hz[.]sh'); do kill -9 -- -$p 2>/dev/null; done; rm -f $P.sh"""
HOLD_ON = """P=/data/local/tmp/chieu-man-hinh-giu-hz
pgrep -f 'giu-hz[.]sh' >/dev/null && exit
cat > $P.sh <<'EOF'
while :; do
  settings put system thermal_limit_refresh_rate 0
  logcat -T 1 -v raw -s SettingsProvider:I | while read -r l; do case "$l" in
    *thermal_limit_refresh_rate,value:[1-9]*) settings put system thermal_limit_refresh_rate 0;; esac; done
  sleep 5
done
EOF
setsid nohup sh $P.sh >/dev/null 2>&1 </dev/null &"""

DEFAULTS = {
    "hw": None, "name": "", "kind": "phone", "brand": "", "model": "", "android": "", "sdk": 0,
    "size": None, "addresses": [], "volume": 80, "muted": False, "quality": "native",
    "always_audio": True, "screen_off": False, "hold_hz": False, "fps": True, "windows": {}, "games": {},
    "fullscreen": False, "marks": True, "sens": 50,  # marks: hiện phím trên hình khi chơi. sens: độ nhạy chuột dùng gần nhất, cho game chưa cài lần nào
}
SEEDS = {  # hai thiết bị của người dùng, có sẵn thẻ ngay lần mở đầu tiên
    "s25ultra": {"name": "Galaxy S25 Ultra", "kind": "phone", "brand": "samsung", "size": [1440, 3120]},
    "xiaomipad": {"name": "Xiaomi Pad", "kind": "tablet", "brand": "xiaomi"},
}


# ----------------------------------------------------------------------------- lưu cấu hình
class Store:
    def __init__(self, path: Path = CONFIG_FILE):
        self.path = path
        self.lock = threading.Lock()
        self.dirty = False  # có thay đổi âm lượng chưa ghi ra đĩa
        try:
            saved = json.loads(path.read_text(encoding="utf-8")).get("devices", {})
        except (OSError, ValueError, AttributeError):
            saved = {}
        self.devices = {}
        for key, seed in {**SEEDS, **saved}.items():
            self.devices[key] = {**json.loads(json.dumps(DEFAULTS)), **SEEDS.get(key, {}), **saved.get(key, {})}
        self._import(path.with_name("bo_cuc_moi.json"))

    def _import(self, path: Path) -> None:
        """Nhận thiết lập soạn sẵn: {máy: {"games": {tên gói: [nút]}, ...}}. Nhận xong thì xoá file để lần sau không đè lên."""
        try:
            for key, new in json.loads(path.read_text(encoding="utf-8")).items():
                games = {**self.devices[key]["games"], **new.get("games", {})}
                self.devices[key].update({**new, "games": games})
            self.save()
            if not self.dirty:
                path.unlink()
        except (OSError, ValueError, KeyError, AttributeError):
            pass  # không có file, hoặc file hỏng: giữ nguyên bố cục cũ

    def save(self) -> None:
        with self.lock:
            self.dirty = False
            tmp = self.path.with_suffix(".tmp")
            try:
                tmp.write_text(json.dumps({"devices": self.devices}, indent=2, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, self.path)
            except (OSError, RuntimeError):  # đĩa bận, hoặc luồng khác đang sửa: lần sau ghi lại
                self.dirty = True


class Dev:
    def __init__(self, key: str, cfg: dict):
        self.key, self.cfg = key, cfg
        self.state = OFF
        self.message = ""
        self.tone = "muted"          # muted | ok | warn | error
        self.links: dict = {}        # serial ADB -> "usb" / "wifi" đang thấy được
        self.link: Optional[str] = None
        self.need_help = False       # giao diện hiện nút xem hướng dẫn
        self.notice = ""             # cảnh báo khi đang chiếu (vd Xiaomi chặn điều khiển)
        self.fps: Optional[int] = None  # số khung hình scrcpy vẽ lên cửa sổ trong giây vừa rồi
        self.blocked = False         # ứng dụng đang mở cấm quay màn hình nên Android bôi đen
        self.hwnd: Optional[int] = None
        self.proc: Optional[subprocess.Popen] = None
        self.cancel = threading.Event()
        self.restart = False
        self.volume_dirty = threading.Event()
        self.rev = 0

    def set(self, **kw) -> None:
        if any(getattr(self, k) != v for k, v in kw.items()):
            for k, v in kw.items():
                setattr(self, k, v)
            self.rev += 1

    @property
    def link_kind(self) -> str:
        return "Wi-Fi" if self.link and core.Device(self.link, "device").is_network else "USB"


# ----------------------------------------------------------------------------- đọc thông tin máy
PROBE = ("for p in ro.serialno ro.product.manufacturer ro.product.model ro.product.marketname "
         "ro.build.version.release ro.build.version.sdk; do echo \"$p=$(getprop $p)\"; done; "
         "wm size; wm density; dumpsys window displays | grep -m1 -o 'cur=[0-9]*x[0-9]*'")


# Ứng dụng đặt cờ SECURE (phim, ngân hàng...) thì Android bôi đen nội dung khi quay/chiếu.
WINDOWS = "dumpsys window windows | grep -E '^ *Window #| fl=|isOnScreen=|isVisible='"


def screen_is_blocked(out: str) -> bool:
    for block in re.split(r"^ *Window #\d+ ", out, flags=re.MULTILINE)[1:]:
        name = block.split("\n", 1)[0]
        if ("/" in name or "NotificationShade" in name) and re.search(r" fl=.*\bSECURE\b", block) \
                and "isVisible=true" in block and "isOnScreen=false" not in block:
            return True
    return False


def parse_probe(out: str) -> Optional[dict]:
    props = dict(re.findall(r"^(ro\.[\w.]+)=(.*?)\s*$", out, re.MULTILINE))
    if not props.get("ro.serialno"):
        return None
    sizes = {k.lower(): [int(w), int(h)] for k, w, h in re.findall(r"(Physical|Override) size: (\d+)x(\d+)", out)}
    dens = {k.lower(): int(v) for k, v in re.findall(r"(Physical|Override) density: (\d+)", out)}
    size = sizes.get("override") or sizes.get("physical")
    density = dens.get("override") or dens.get("physical") or 420
    cur = re.search(r"cur=(\d+)x(\d+)", out)
    model = props.get("ro.product.model", "")
    is_s25u = bool(core.S25U_MODEL_RE.match(model))
    return {
        "hw": props["ro.serialno"],
        "brand": props.get("ro.product.manufacturer", "").lower(),
        "model": model,
        "name": "Galaxy S25 Ultra" if is_s25u else (props.get("ro.product.marketname") or model),
        "android": props.get("ro.build.version.release", ""),
        "sdk": int(props.get("ro.build.version.sdk") or 0),
        "size": size,
        "kind": "tablet" if size and min(size) * 160 / density >= 600 else "phone",
        "now": [int(cur.group(1)), int(cur.group(2))] if cur else size,  # kích thước theo chiều đang cầm
        "is_s25u": is_s25u,
    }


# ----------------------------------------------------------------------------- tính cửa sổ và lệnh scrcpy
def window_args(cfg: dict, now: Optional[list], work: win.Rect, visible=win.point_on_screen) -> list:
    """Chỉ truyền MỘT cạnh: scrcpy tự tính cạnh kia từ khung hình thật nên tỉ lệ luôn đúng."""
    w, h = now or cfg["size"] or (1080, 2340)
    portrait = h >= w
    saved = cfg["windows"].get("portrait" if portrait else "landscape")
    title = 48
    if saved and visible(saved["x"] + 40, saved["y"] + 20):
        x, y, long = saved["x"], saved["y"], saved["long"]
    else:
        fit = min((work.w * 0.66) / w, (work.h - title - 24) / h, 1.0)
        long = int(max(w, h) * fit)
        tablet = cfg["kind"] == "tablet"
        x = work.x + int(work.w * (0.28 if tablet else 0.04))
        y = work.y + title
    return [f"--window-x={x}", f"--window-y={y}", f"--window-{'height' if portrait else 'width'}={long}"]


def build_command(scrcpy: str, dev: Dev, info: dict, opts: dict, work: win.Rect) -> list:
    cfg = dev.cfg
    usb = dev.link_kind == "USB"
    max_size, usb_rate, wifi_rate = QUALITY[cfg["quality"]]
    cmd = [
        scrcpy, f"--serial={dev.link}", f"--window-title={cfg['name']}",
        f"--video-codec={opts['codec']}", f"--video-bit-rate={usb_rate if usb else wifi_rate}",
        f"--max-fps={120 if usb else 60}", f"--keyboard={opts['keyboard']}",
        f"--audio-source={opts['audio']}", "--keep-active", "--disable-screensaver", "--no-terminal-title",
        "--print-fps",
    ]
    if opts.get("low_latency"):
        # Bộ mã hoá của máy mặc định chạy thong thả nên hình chuyển động nhanh bị dồn khung. Đo trên Xiaomi Pad 8
        # (USB, 3200x2136): trễ từ lúc máy vẽ tới lúc laptop nhận giảm từ 186 ms còn 24 ms.
        # Đừng thêm frame-rate=120: pad từ chối ở độ phân giải gốc và scrcpy tự hạ xuống 2560.
        cmd.append("--video-codec-options=operating-rate=240,vendor.qti-ext-enc-low-latency.enable=1")
    if usb:
        cmd.append("--audio-buffer=30")  # mặc định 50 ms; Wi-Fi giữ mặc định để tiếng không bị rè
    if max_size:
        cmd.append(f"--max-size={max_size}")
    if cfg["screen_off"]:
        cmd.append("--turn-screen-off")
    if cfg["fullscreen"]:
        cmd.append("--fullscreen")
    return cmd + window_args(cfg, info.get("now"), work)


# ----------------------------------------------------------------------------- engine
class Engine:
    def __init__(self, store: Optional[Store] = None):
        self.store = store or Store()
        self.devs = {k: Dev(k, c) for k, c in self.store.devices.items()}
        self.tools: Optional[core.Tools] = None
        self.adb: Optional[core.Adb] = None
        self.status = "Đang khởi động…"
        self.needs_setup = False
        self.unauthorized = False
        self.closing = threading.Event()
        self._info: dict = {}            # serial ADB -> thông tin đã đọc
        self._scan_lock = threading.Lock()
        self.work = win.Rect(0, 0, 1920, 1040)

    # ---- khởi động
    def start(self) -> None:
        self._thread(self._boot)

    def _thread(self, fn, *args) -> None:
        threading.Thread(target=fn, args=args, daemon=True).start()

    def _boot(self) -> None:
        self.tools = self.tools or core.find_tools()
        if not self.tools:
            self.status = "Cần tải scrcpy (khoảng 10 MB, từ GitHub chính thức) để chiếu màn hình."
            self.needs_setup = True
            return
        self.adb = core.Adb(self.tools.adb)
        self.adb.run("start-server", timeout=30)
        self.status = ""
        while not self.closing.wait(2):
            try:
                self.scan()
                if self.store.dirty:
                    self.store.save()
            except Exception as e:  # một lần quét lỗi không được làm chết luồng quét
                self._log("scan", repr(e))

    def install(self) -> None:
        """Người dùng đã bấm nút Tải scrcpy."""
        def work():
            self.tools = core.install_scrcpy(assume_yes=True)
            if self.tools:
                self._boot()
            else:
                self.status = "Chưa tải được scrcpy. Kiểm tra mạng rồi thử lại."
                self.needs_setup = True
        self.needs_setup = False
        self.status = "Đang tải scrcpy…"
        self._thread(work)

    # ---- quét thiết bị
    def scan(self) -> None:
        with self._scan_lock:
            seen = self.adb.devices()
            self.unauthorized = any(d.state == "unauthorized" for d in seen)
            live = {d.serial for d in seen if d.state == "device"}
            for serial in live - self._info.keys():
                info = parse_probe(self.adb.shell(serial, PROBE))
                if info:
                    self._info[serial] = info
            for serial in self._info.keys() - live:
                del self._info[serial]
            links: dict = {}
            for serial, info in self._info.items():
                dev = self._bind(info)
                kind = "wifi" if core.Device(serial, "device").is_network else "usb"
                links.setdefault(dev.key, {})[serial] = kind
            for dev in list(self.devs.values()):
                dev.set(links=links.get(dev.key, {}))
                if dev.state == READY and dev.link not in dev.links:
                    if dev.links:
                        dev.set(link=self._best(dev), message=self._ready_text(dev))
                    else:
                        dev.set(state=OFF, link=None, message="Đã mất kết nối. Cắm lại cáp hoặc bấm Kết nối.",
                                tone="warn")

    def _bind(self, info: dict) -> Dev:
        """Gắn máy thật vào thẻ của nó theo số serial phần cứng (giống nhau giữa USB và Wi-Fi)."""
        dev = next((d for d in self.devs.values() if d.cfg["hw"] == info["hw"]), None)
        if not dev:
            if info["is_s25u"]:
                key = "s25ultra"
            elif info["brand"] in XIAOMI and info["kind"] == "tablet":
                key = "xiaomipad"
            else:
                key = None
            if not key or self.devs[key].cfg["hw"]:
                key = info["hw"]
                cfg = {**json.loads(json.dumps(DEFAULTS))}
                self.store.devices[key] = cfg
                self.devs[key] = Dev(key, cfg)
            dev = self.devs[key]
        fresh = {k: info[k] for k in ("hw", "brand", "model", "name", "android", "sdk", "kind")}
        fresh["size"] = info["size"] or dev.cfg["size"]
        if any(dev.cfg[k] != v for k, v in fresh.items()):
            dev.cfg.update(fresh)
            dev.rev += 1
            self.store.save()
        return dev

    @staticmethod
    def _best(dev: Dev) -> str:
        return min(dev.links, key=lambda s: dev.links[s] != "usb")  # có cáp thì dùng cáp

    @staticmethod
    def _ready_text(dev: Dev) -> str:
        return f"Đã kết nối qua {dev.link_kind}"

    # ---- kết nối
    def connect(self, dev: Dev) -> None:
        if dev.state == OFF and self.adb:
            dev.cancel.clear()
            dev.set(state=CONNECTING, message="Đang tìm thiết bị…", tone="muted", need_help=False, notice="")
            self._thread(self._connect, dev)

    def _connect(self, dev: Dev) -> None:
        if self._find(dev, wait_authorize=True):
            self._attach(dev)
        elif dev.cancel.is_set():
            dev.set(state=OFF, message="", tone="muted")
        else:
            dev.set(state=OFF, message="Chưa tìm thấy thiết bị. Cắm cáp USB hoặc ghép nối Wi-Fi.",
                    tone="warn", need_help=True)

    def _find(self, dev: Dev, wait_authorize: bool = False) -> bool:
        self.scan()
        if not dev.links:
            _, mdns = self.adb.run("mdns", "services", timeout=6)
            for addr in dict.fromkeys(dev.cfg["addresses"] + core.parse_mdns(mdns)):
                if dev.cancel.is_set():
                    return False
                self.adb.run("disconnect", addr, timeout=4)  # bỏ trạng thái "offline" cũ
                if self.adb.connect(addr, timeout=5) and self.adb.wait_ready(addr, 4):
                    self.scan()
                    if dev.links:
                        break
        end = time.time() + 60
        while wait_authorize and not dev.links and self.unauthorized and time.time() < end:
            dev.set(message="Mở khoá thiết bị rồi bấm “Cho phép” gỡ lỗi USB.", tone="warn")
            if dev.cancel.wait(1):
                return False
            self.scan()
        return bool(dev.links)

    def _attach(self, dev: Dev) -> None:
        link = self._best(dev)
        if re.fullmatch(r"[\d.]+:\d+", link):
            self._remember(dev, link)
        dev.link = link
        dev.set(state=READY, message=self._ready_text(dev), tone="ok", need_help=False)
        dev.rev += 1
        self._thread(self._hold_hz, dev)
        self.store.save()

    def _remember(self, dev: Dev, addr: str) -> None:
        dev.cfg["addresses"] = ([addr] + [a for a in dev.cfg["addresses"] if a != addr])[:4]
        self.store.save()

    def disconnect(self, dev: Dev) -> None:
        dev.cancel.set()
        if dev.state == READY:
            link = dev.link
            dev.set(state=OFF, link=None, message="", tone="muted")
            if link and core.Device(link, "device").is_network:
                self._thread(self.adb.run, "disconnect", link)

    def go_wifi(self, dev: Dev) -> None:
        """Đang cắm cáp: bật ADB qua Wi-Fi để rút cáp."""
        if dev.state == READY and dev.link_kind == "USB":
            dev.set(state=CONNECTING, message="Đang chuyển sang Wi-Fi…", tone="muted")
            self._thread(self._go_wifi, dev)

    def _go_wifi(self, dev: Dev) -> None:
        usb = dev.link
        ip = core.parse_wifi_ip(self.adb.shell(usb, "ip -f inet addr show wlan0"), self.adb.shell(usb, "ip route"))
        if not ip:
            dev.set(state=READY, message="Thiết bị chưa bật Wi-Fi. Vẫn đang dùng USB.", tone="warn")
            return
        addr = f"{ip}:{core.TCPIP_PORT}"
        self.adb.run("tcpip", str(core.TCPIP_PORT), serial=usb)
        time.sleep(2)
        for _ in range(4):
            if self.adb.connect(addr) and self.adb.wait_ready(addr, 5):
                self._remember(dev, addr)
                self.scan()
                dev.link = addr
                dev.set(state=READY, message="Đã kết nối qua Wi-Fi. Có thể rút cáp.", tone="ok")
                self._thread(self._hold_hz, dev)  # lệnh tcpip vừa khởi động lại adb trên máy
                return
            time.sleep(1)
        self.scan()
        if dev.links:
            dev.link = self._best(dev)
            dev.set(state=READY, tone="warn", message="Không nối được Wi-Fi. Máy và laptop phải chung một mạng.")
        else:
            dev.set(state=OFF, link=None, tone="warn", message="Không nối được Wi-Fi. Cắm lại cáp rồi bấm Kết nối.")

    def pair(self, addr: str, code: str, done) -> None:
        """Ghép nối 'Gỡ lỗi không dây'. done(ok, thông báo) được gọi từ luồng nền."""
        def work():
            _, out = self.adb.run("pair", addr, code, timeout=30)
            if "successfully paired" not in out.lower():
                done(False, "Ghép nối không thành công. Mã chỉ dùng được khi hộp thoại trên máy còn mở.")
                return
            host = addr.split(":")[0]
            for _ in range(10):
                _, mdns = self.adb.run("mdns", "services", timeout=6)
                for found in core.parse_mdns(mdns):
                    if found.startswith(host + ":") and self.adb.connect(found):
                        self.scan()
                        done(True, "Đã ghép nối. Bấm Kết nối ở thẻ thiết bị.")
                        return
                time.sleep(1)
            done(True, "Đã ghép nối. Nhập tiếp “Địa chỉ IP và cổng” ở màn hình Gỡ lỗi không dây vào ô bên dưới.")
        self._thread(work)

    def connect_address(self, addr: str, done) -> None:
        def work():
            full = addr if ":" in addr else f"{addr}:{core.TCPIP_PORT}"
            if self.adb.connect(full) and self.adb.wait_ready(full, 6):
                self.scan()
                done(True, "Đã thấy thiết bị. Bấm Kết nối ở thẻ thiết bị.")
            else:
                done(False, f"Không kết nối được tới {full}.")
        self._thread(work)

    # ---- chiếu màn hình
    def start_mirror(self, dev: Dev) -> None:
        if dev.state == READY:
            dev.cancel.clear()
            dev.set(state=STARTING, message="Đang mở màn hình…", tone="muted", notice="")
            self._thread(self._mirror_loop, dev)

    def stop_mirror(self, dev: Dev) -> None:
        dev.cancel.set()

    def update(self, dev: Dev, **kw) -> None:
        """Đổi cài đặt của thiết bị. Âm lượng áp dụng ngay, cài đặt video thì mở lại cửa sổ chiếu."""
        changed = {k: v for k, v in kw.items() if dev.cfg[k] != v}
        if not changed:
            return
        dev.cfg.update(changed)
        dev.rev += 1
        if changed.keys() & {"volume", "muted"}:
            dev.volume_dirty.set()
            self.store.dirty = True  # kéo thanh trượt gọi liên tục, để luồng quét ghi sau
            return
        if "hold_hz" in changed:
            self._thread(self._hold_hz, dev)
        if dev.state == MIRRORING and changed.keys() - {"hold_hz", "fps"}:
            dev.restart = True
        self.store.save()

    def _mirror_loop(self, dev: Dev) -> None:
        win.com_init()
        opts = {"codec": "h265", "keyboard": "uhid", "audio": "playback", "low_latency": True}
        tries = 0
        while not dev.cancel.is_set():
            info = parse_probe(self.adb.shell(dev.link, PROBE)) or {}
            # "playback" thu tiếng trước khi qua nút âm lượng của máy: máy tắt tiếng, laptop vẫn nghe. Cần Android 13.
            if not dev.cfg["always_audio"] or dev.cfg["sdk"] < 33:
                opts["audio"] = "output"
            elif not opts.get("playback_failed"):
                opts["audio"] = "playback"
            dev.restart = False
            started = time.time()
            rc, log = self._run_scrcpy(dev, info, opts)
            text = "".join(log).lower()
            quick = time.time() - started < 20
            if dev.cancel.is_set() or rc == 0 and not dev.restart:
                break
            if dev.restart:
                dev.set(state=STARTING, message="Đang áp dụng cài đặt…", tone="muted")
                continue
            if rc == core.EXIT_DISCONNECTED:
                if self._reconnect(dev):
                    continue
                return
            tries += 1
            if quick and tries <= 4 and self._fallback(opts, text):
                continue
            errors = [line.split("ERROR:", 1)[1].strip() for line in log if "ERROR:" in line]
            dev.set(state=READY, hwnd=None, tone="error",
                    message=f"Không chiếu được: {errors[-1][:90]}" if errors else "Không chiếu được. Thử lại lần nữa.")
            return
        dev.set(state=READY, hwnd=None, notice="", message=self._ready_text(dev), tone="ok")

    @staticmethod
    def _fallback(opts: dict, text: str) -> bool:
        if opts["keyboard"] == "uhid" and "uhid" in text:
            opts["keyboard"] = "sdk"
        elif opts.get("low_latency"):
            opts["low_latency"] = False  # bộ mã hoá của máy không nhận tuỳ chọn trễ thấp
        elif opts["codec"] == "h265":
            opts["codec"] = "h264"
        elif opts["keyboard"] == "uhid":
            opts["keyboard"] = "sdk"
        else:
            return False
        return True

    def _reconnect(self, dev: Dev) -> bool:
        dev.set(state=CONNECTING, hwnd=None, message="Mất kết nối. Đang nối lại…", tone="warn")
        end = time.time() + 40
        while time.time() < end and not dev.cancel.wait(1.5):
            if self._find(dev):
                dev.link = self._best(dev)
                dev.set(state=STARTING, message="Đang mở lại màn hình…", tone="muted")
                return True
        dev.set(state=OFF, link=None, message="" if dev.cancel.is_set() else "Đã mất kết nối với thiết bị.",
                tone="warn")
        return False

    def _run_scrcpy(self, dev: Dev, info: dict, opts: dict) -> tuple:
        cmd = build_command(self.tools.scrcpy, dev, info, opts, self.work)
        self._log(dev.key, "> " + " ".join(cmd[1:]), new=True)
        log: list = []
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", bufsize=1,
                                env=dict(os.environ, ADB=self.tools.adb), creationflags=win.NO_WINDOW)
        dev.proc = proc
        reader = threading.Thread(target=self._read_log, args=(dev, proc, opts, log), daemon=True)
        reader.start()
        threading.Thread(target=self._watch_blocked, args=(dev, proc), daemon=True).start()
        self._thread(self._hold_hz, dev)
        last_volume = 0.0
        geometry, saved_at, settle, full = None, time.time(), 0.0, dev.cfg["fullscreen"]
        while proc.poll() is None:
            if dev.cancel.is_set() or dev.restart or self.closing.is_set():
                self._close(dev, proc)
                break
            if not dev.hwnd or not win.is_window(dev.hwnd):
                hwnd = win.find_window(proc.pid)
                if hwnd:
                    dev.set(hwnd=hwnd, state=MIRRORING, message=f"Đang chiếu qua {dev.link_kind}", tone="ok")
            else:
                now = self._geometry(dev.hwnd)
                if now and geometry and now["key"] != geometry["key"]:
                    settle = time.time() + 0.6  # máy vừa xoay: scrcpy giữ góc trên trái nên cửa sổ có thể tràn
                if now and time.time() < settle:
                    win.keep_on_screen(dev.hwnd)
                    now = self._geometry(dev.hwnd)
                geometry = now or geometry
                full = False if now else full or win.is_fullscreen(dev.hwnd)
                if time.time() - saved_at > 3:
                    saved_at = time.time()
                    self._save_geometry(dev, geometry, full)
            # Âm lượng: áp dụng ngay khi kéo, và nhắc lại mỗi giây vì Windows tạo phiên mới khi đổi loa/tai nghe.
            if dev.volume_dirty.is_set() or time.time() - last_volume > 1:
                dev.volume_dirty.clear()
                last_volume = time.time()
                win.set_process_volume(proc.pid, dev.cfg["volume"] / 100, dev.cfg["muted"])
            dev.volume_dirty.wait(0.12)
        proc.wait()
        reader.join(timeout=2)
        self._save_geometry(dev, geometry, full)
        dev.proc = None
        dev.fps = None
        dev.set(hwnd=None, blocked=False)
        return proc.returncode, log

    def _hold_hz(self, dev: Dev) -> None:
        """Máy Xiaomi: bật hoặc tắt script giữ tần số màn hình nằm trên máy, theo công tắc."""
        if dev.link and dev.cfg["brand"] in XIAOMI:
            self.adb.shell(dev.link, HOLD_ON if dev.cfg["hold_hz"] else HOLD_OFF)

    def _watch_blocked(self, dev: Dev, proc) -> None:
        link = dev.link
        while proc.poll() is None and not self.closing.is_set():
            out = self.adb.shell(link, WINDOWS, 8)
            if dev.proc is not proc:
                return
            dev.set(blocked=screen_is_blocked(out))
            time.sleep(2)

    def _read_log(self, dev: Dev, proc, opts: dict, log: list) -> None:
        for line in proc.stdout:
            fps = re.search(r"INFO: (\d+) fps", line)
            if fps:  # mỗi giây một dòng: chỉ để hiện, không ghi nhật ký
                dev.fps = int(fps[1])
                continue
            log.append(line)
            self._log(dev.key, line.rstrip())
            low = line.lower()
            if "inject_events" in low:
                dev.set(notice="control")
            elif "could not inject char" not in low and (
                    "audio capture error" in low or "could not capture audio" in low
                    or "audio disabled" in low
                    or ("demuxer 'audio'" in low and ("disabled" in low or "error" in low))):
                if opts["audio"] == "playback" and not opts.get("playback_failed"):
                    opts["playback_failed"] = True
                    opts["audio"] = "output"
                    dev.restart = True
                elif opts["audio"] == "output":
                    dev.set(notice="audio")

    @staticmethod
    def _close(dev: Dev, proc) -> None:
        if dev.hwnd and win.is_window(dev.hwnd):
            win.close_window(dev.hwnd)  # đóng nhẹ nhàng để scrcpy trả lại trạng thái màn hình/âm thanh của máy
            try:
                proc.wait(3)
                return
            except subprocess.TimeoutExpired:
                pass
        proc.terminate()

    @staticmethod
    def _geometry(hwnd: int) -> Optional[dict]:
        if not win.is_window(hwnd) or win.is_minimized(hwnd):
            return None
        r, (screen, _) = win.client_rect(hwnd), win.monitor_rects(hwnd)
        if r.w < 80 or r.h < 80 or r.w >= screen.w or r.h >= screen.h:
            return None  # toàn màn hình hoặc phóng to: không ghi nhớ
        return {"key": "portrait" if r.h >= r.w else "landscape", "x": r.x, "y": r.y, "long": max(r.w, r.h)}

    def _save_geometry(self, dev: Dev, g: Optional[dict], full: bool) -> None:
        value = g and {"x": g["x"], "y": g["y"], "long": g["long"]}
        if g and dev.cfg["windows"].get(g["key"]) != value or dev.cfg["fullscreen"] != full:
            if g:
                dev.cfg["windows"][g["key"]] = value
            dev.cfg["fullscreen"] = full
            self.store.save()

    # ---- thoát
    def shutdown(self) -> None:
        self.closing.set()
        for dev in self.devs.values():
            dev.cancel.set()
        end = time.time() + 4
        while time.time() < end and any(d.proc for d in self.devs.values()):
            time.sleep(0.05)
        self.store.save()

    @staticmethod
    def _log(name: str, line: str, new: bool = False) -> None:
        try:
            LOG_DIR.mkdir(exist_ok=True)
            with open(LOG_DIR / f"{name}.log", "w" if new else "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%H:%M:%S')} {line}\n")
        except OSError:
            pass
