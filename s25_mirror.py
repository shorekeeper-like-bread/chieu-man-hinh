#!/usr/bin/env python3
"""
s25_mirror.py - Tự động kết nối, chiếu màn hình và điều khiển Samsung Galaxy S25 Ultra từ Windows 11.

Dựa trên scrcpy (https://github.com/Genymobile/scrcpy) và ADB. Chỉ cần Python 3.9+ (thư viện chuẩn).

Luồng chạy:
  1. Tìm scrcpy + adb (thư mục tools/, PATH, winget). Thiếu thì hỏi để tải bản chính thức từ GitHub.
  2. Khởi động ADB server.
  3. Tìm điện thoại: USB -> địa chỉ Wi-Fi đã lưu -> mDNS (Gỡ lỗi không dây Android 11+). Chưa thấy thì chờ.
  4. (Tuỳ chọn --wifi) chuyển ADB sang Wi-Fi để rút cáp.
  5. Chạy scrcpy với tham số tối ưu cho S25 Ultra; lỗi codec/bàn phím thì tự thử cấu hình dự phòng;
     mất kết nối giữa chừng thì tự chờ và nối lại.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

APP_DIR = Path(__file__).resolve().parent
TOOLS_DIR = APP_DIR / "tools"
CONFIG_FILE = APP_DIR / "s25_config.json"
GITHUB_LATEST = "https://api.github.com/repos/Genymobile/scrcpy/releases/latest"

TCPIP_PORT = 5555
MIN_SCRCPY = (2, 4)  # cần cho --keyboard=uhid
# S25 Ultra: SM-S938x (B/U/U1/W/N/0...), bản Nhật SC-52F / SCG32, mã thiết bị "pa3q".
S25U_MODEL_RE = re.compile(r"^(SM[-_]S938|SC[-_]52F|SCG32)", re.IGNORECASE)
S25U_CODENAME = "pa3q"
# Không để adb.exe/scrcpy.exe bật cửa sổ console đen khi gọi từ app giao diện (mirror_app.py).
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IP_RE = r"(\d{1,3}(?:\.\d{1,3}){3})"

# (max-size, bit-rate) theo mức chất lượng và kiểu kết nối. max-size 0 = độ phân giải gốc.
# Màn hình S25 Ultra: 1440x3120 (QHD+), mặc định One UI chạy 1080x2340 (FHD+).
PROFILES = {
    "high":     {"usb": (0, "24M"),    "wifi": (2340, "16M")},
    "balanced": {"usb": (2340, "16M"), "wifi": (1920, "10M")},
    "fast":     {"usb": (1600, "8M"),  "wifi": (1280, "4M")},
}

# Mã thoát của scrcpy: 0 = đóng cửa sổ bình thường, 1 = lỗi, 2 = mất kết nối với thiết bị.
EXIT_DISCONNECTED = 2


# ----------------------------------------------------------------------------- in ra màn hình
def _setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if os.name == "nt":
        os.system("")  # bật màu ANSI trên console Windows


def info(msg: str) -> None:
    print(f"\033[36m[*]\033[0m {msg}", flush=True)


def ok(msg: str) -> None:
    print(f"\033[32m[OK]\033[0m {msg}", flush=True)


def warn(msg: str) -> None:
    print(f"\033[33m[!]\033[0m {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"\033[31m[X]\033[0m {msg}", file=sys.stderr, flush=True)


# ----------------------------------------------------------------------------- cấu hình lưu lại
def load_config() -> dict:
    try:
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(cfg: dict) -> None:
    try:
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        warn(f"Không lưu được {CONFIG_FILE.name}: {e}")


def remember_address(addr: str) -> None:
    cfg = load_config()
    old = [a for a in cfg.get("wifi_addresses", []) if a != addr]
    cfg["wifi_addresses"] = [addr] + old[:4]
    save_config(cfg)


# ----------------------------------------------------------------------------- tìm / cài scrcpy
@dataclass
class Tools:
    scrcpy: str
    adb: str
    version: tuple


def parse_version(text: str) -> tuple:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)


def scrcpy_version(exe: str) -> tuple:
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=20, creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired):
        return (0, 0, 0)
    m = re.search(r"scrcpy\s+v?(\d+\.\d+(?:\.\d+)?)", out)
    return parse_version(m.group(1)) if m else (0, 0, 0)


def _candidate_dirs() -> list:
    dirs = []
    if TOOLS_DIR.is_dir():
        local = [p for p in TOOLS_DIR.glob("scrcpy*") if (p / "scrcpy.exe").is_file()]
        dirs += sorted(local, key=lambda p: parse_version(p.name), reverse=True)
    on_path = shutil.which("scrcpy")
    if on_path:
        dirs.append(Path(on_path).resolve().parent)
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        winget = Path(local_app, "Microsoft", "WinGet", "Packages")
        found = [p for p in winget.glob("Genymobile.scrcpy_*/scrcpy-win64-*") if (p / "scrcpy.exe").is_file()]
        dirs += sorted(found, key=lambda p: parse_version(p.name), reverse=True)
    return dirs


def find_tools() -> Optional[Tools]:
    for d in _candidate_dirs():
        exe = d / "scrcpy.exe"
        if not exe.is_file():
            continue
        # Dùng adb đi kèm scrcpy để tránh hai bản adb khác nhau giành nhau ADB server.
        adb = d / "adb.exe"
        adb_path = str(adb) if adb.is_file() else shutil.which("adb")
        if adb_path:
            return Tools(str(exe), adb_path, scrcpy_version(str(exe)))
    return None


def _http_get(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers={
        "User-Agent": "scrcpy-launcher-script",
        "Accept": "application/vnd.github+json",
    })
    return urllib.request.urlopen(req, timeout=timeout)


def latest_release_asset() -> tuple:
    """Trả về (tag, tên file, url tải, sha256 hoặc None) của bản scrcpy win64 mới nhất."""
    with _http_get(GITHUB_LATEST) as r:
        data = json.load(r)
    for a in data.get("assets", []):
        if re.fullmatch(r"scrcpy-win64-v[\d.]+\.zip", a.get("name", "")):
            digest = a.get("digest") or ""
            sha = digest.split(":", 1)[1] if digest.startswith("sha256:") else None
            if not sha:  # bản cũ: hash nằm trong ghi chú phát hành
                m = re.search(re.escape(a["name"]) + r"\W+(?:SHA-?256\W+)?([0-9a-fA-F]{64})", data.get("body") or "")
                sha = m.group(1) if m else None
            return data.get("tag_name", "?"), a["name"], a["browser_download_url"], sha
    raise RuntimeError("Không tìm thấy file scrcpy-win64-*.zip trong bản phát hành mới nhất.")


def install_scrcpy(assume_yes: bool) -> Optional[Tools]:
    info("Đang hỏi GitHub bản scrcpy mới nhất...")
    try:
        tag, name, url, sha = latest_release_asset()
    except Exception as e:
        fail(f"Không lấy được thông tin bản phát hành: {e}")
        return None

    print(f"    Sẽ tải {name} ({tag}) từ GitHub chính thức của scrcpy (Genymobile), giải nén vào:\n    {TOOLS_DIR}")
    if not assume_yes:
        if not sys.stdin.isatty():
            fail("Cần xác nhận để tải scrcpy. Chạy lại với --yes hoặc chạy trong cửa sổ console.")
            return None
        try:
            answer = input("    Tải về bây giờ? [Y/n] ").strip().lower()
        except EOFError:
            answer = "n"
            print()
        if answer not in ("", "y", "yes", "c", "co", "có"):
            return None

    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = TOOLS_DIR / name
    h = hashlib.sha256()
    try:
        with _http_get(url, timeout=60) as r, open(zip_path, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while chunk := r.read(256 * 1024):
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if total:
                    print(f"\r    Đang tải: {done * 100 // total:3d}% ({done // 1048576} MB)", end="", flush=True)
        print()
    except Exception as e:
        fail(f"Tải thất bại: {e}")
        zip_path.unlink(missing_ok=True)
        return None

    if sha:
        if h.hexdigest().lower() != sha.lower():
            fail("SHA-256 không khớp, đã xoá file tải về. Hãy thử lại.")
            zip_path.unlink(missing_ok=True)
            return None
        ok("Đã kiểm tra SHA-256.")
    else:
        warn("Bản phát hành không có SHA-256 để đối chiếu, bỏ qua bước kiểm tra.")

    root = TOOLS_DIR.resolve()
    with zipfile.ZipFile(zip_path) as z:
        for member in z.namelist():  # chặn đường dẫn thoát ra ngoài thư mục (zip slip)
            if not (root / member).resolve().is_relative_to(root):
                fail(f"File zip có đường dẫn lạ: {member}")
                return None
        z.extractall(root)
    zip_path.unlink(missing_ok=True)
    ok(f"Đã cài scrcpy {tag} vào {TOOLS_DIR}")
    return find_tools()


# ----------------------------------------------------------------------------- ADB
@dataclass
class Device:
    serial: str
    state: str
    props: dict = field(default_factory=dict)

    @property
    def model(self) -> str:
        return self.props.get("model", "").replace("_", "-")

    @property
    def is_network(self) -> bool:
        return ":" in self.serial or "_adb-tls-connect" in self.serial

    @property
    def is_s25u(self) -> bool:
        return bool(S25U_MODEL_RE.match(self.model)) or self.props.get("device", "").startswith(S25U_CODENAME)

    @property
    def label(self) -> str:
        kind = "Wi-Fi" if self.is_network else "USB"
        return f"{self.model or '?'} [{kind}] {self.serial}"


def parse_devices(output: str) -> list:
    devices = []
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith(("List of devices", "*", "adb ")):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        props = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
        devices.append(Device(parts[0], parts[1], props))
    return devices


def parse_wifi_ip(addr_out: str, route_out: str = "") -> Optional[str]:
    m = re.search(rf"inet {IP_RE}/", addr_out or "")
    if m and not m.group(1).startswith("127."):
        return m.group(1)
    for line in (route_out or "").splitlines():
        if "wlan" in line:
            m = re.search(rf"src {IP_RE}", line)
            if m:
                return m.group(1)
    return None


def parse_mdns(output: str) -> list:
    return [m.group(1) for m in re.finditer(rf"_adb-tls-connect\._tcp\.?\s+({IP_RE}:\d+)", output or "")]


class Adb:
    def __init__(self, path: str):
        self.path = path

    def run(self, *args: str, serial: Optional[str] = None, timeout: float = 15) -> tuple:
        cmd = [self.path] + (["-s", serial] if serial else []) + list(args)
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=timeout, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return 124, "timeout"
        except OSError as e:
            return 127, str(e)
        return p.returncode, (p.stdout + p.stderr).strip()

    def shell(self, serial: str, command: str, timeout: float = 15) -> str:
        return self.run("shell", command, serial=serial, timeout=timeout)[1]

    def devices(self) -> list:
        return parse_devices(self.run("devices", "-l")[1])

    def connect(self, addr: str, timeout: float = 8) -> bool:
        _, out = self.run("connect", addr, timeout=timeout)
        low = out.lower()
        return "connected to" in low and not any(w in low for w in ("unable", "failed", "cannot"))

    def wait_ready(self, serial: str, seconds: float = 8) -> Optional[Device]:
        end = time.time() + seconds
        while time.time() < end:
            for d in self.devices():
                if d.serial == serial and d.state == "device":
                    return d
            time.sleep(0.7)
        return None


def try_network(adb: Adb, quiet: bool = False) -> bool:
    """Thử nối lại các địa chỉ Wi-Fi đã lưu và các điện thoại quảng bá qua mDNS."""
    known = {d.serial for d in adb.devices() if d.state == "device"}
    _, mdns_out = adb.run("mdns", "services", timeout=6)
    addrs = list(dict.fromkeys(load_config().get("wifi_addresses", []) + parse_mdns(mdns_out)))
    for addr in addrs:
        if addr in known:
            return True
        adb.run("disconnect", addr, timeout=4)  # bỏ trạng thái "offline" cũ
        if adb.connect(addr, timeout=5) and adb.wait_ready(addr, 5):
            if not quiet:
                ok(f"Đã kết nối lại qua Wi-Fi: {addr}")
            remember_address(addr)
            return True
    return False


def enable_wifi(adb: Adb, dev: Device) -> Optional[Device]:
    """Đang cắm USB: bật ADB qua TCP/IP rồi kết nối qua Wi-Fi để có thể rút cáp."""
    ip = parse_wifi_ip(adb.shell(dev.serial, "ip -f inet addr show wlan0"), adb.shell(dev.serial, "ip route"))
    if not ip:
        warn("Không lấy được IP Wi-Fi của điện thoại. Điện thoại đã bật Wi-Fi và cùng mạng với máy tính chưa?")
        return None
    addr = f"{ip}:{TCPIP_PORT}"
    info(f"Bật ADB qua Wi-Fi trên {addr}...")
    adb.run("tcpip", str(TCPIP_PORT), serial=dev.serial, timeout=15)
    time.sleep(2)
    for _ in range(5):
        if adb.connect(addr):
            d = adb.wait_ready(addr, 8)
            if d:
                remember_address(addr)
                ok(f"Đã kết nối Wi-Fi {addr}. Bây giờ có thể rút cáp USB.")
                return d
        time.sleep(1.5)
    warn("Không kết nối được qua Wi-Fi (tường lửa Windows hoặc mạng khách có thể chặn cổng 5555).")
    return None


def pair_wireless(adb: Adb, host_port: str, code: str) -> None:
    """Android 11+: Gỡ lỗi không dây -> Ghép nối thiết bị bằng mã ghép nối."""
    info(f"Ghép nối với {host_port}...")
    _, out = adb.run("pair", host_port, code, timeout=30)
    if "successfully paired" not in out.lower():
        fail(f"Ghép nối thất bại: {out}")
        return
    ok("Ghép nối thành công. Đang tìm cổng kết nối qua mDNS...")
    for _ in range(10):
        if try_network(adb):
            return
        time.sleep(1)
    host = host_port.split(":")[0]
    warn("Chưa tự tìm thấy cổng kết nối. Xem 'Địa chỉ IP và cổng' ở màn hình Gỡ lỗi không dây rồi chạy:\n"
         f"    python s25_mirror.py --connect {host}:<cổng>")


def usb_hint() -> None:
    """Xem Windows có thấy điện thoại Samsung qua USB không, để gợi ý driver/cáp."""
    ps = ("Get-PnpDevice -PresentOnly | Where-Object { $_.FriendlyName -match 'SAMSUNG|Galaxy|ADB|Android' } "
          "| ForEach-Object { '{0}|{1}' -f $_.Status, $_.FriendlyName }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=20, creationflags=NO_WINDOW).stdout
    except Exception:
        return
    rows = [line.split("|", 1) for line in out.splitlines() if "|" in line]
    if not rows:
        print("    - Windows chưa thấy điện thoại qua USB: thử cáp khác (cáp có truyền dữ liệu) hoặc cổng USB khác.")
        return
    bad = [name for status, name in rows if status.strip().upper() != "OK"]
    has_adb = any("adb" in name.lower() for _, name in rows)
    if bad:
        print(f"    - Thiết bị USB lỗi driver: {', '.join(bad)} -> cài 'Samsung Android USB Driver' từ trang Samsung.")
    elif not has_adb:
        print("    - Windows thấy điện thoại Samsung nhưng chưa có cổng ADB: kiểm tra 'Gỡ lỗi USB' đã bật chưa;\n"
              "      nếu đã bật mà vẫn không được thì cài 'Samsung Android USB Driver'.")


def print_wait_hint() -> None:
    warn("Chưa thấy S25 Ultra. Đang chờ... (Ctrl+C để thoát)")
    print("""    Cách bật kết nối trên điện thoại:
    - Cài đặt > Thông tin điện thoại > Thông tin phần mềm > chạm 7 lần vào 'Số hiệu bản tạo'.
    - Cài đặt > Tuỳ chọn nhà phát triển > bật 'Gỡ lỗi USB'.
    - One UI: tắt 'Trình chặn tự động' (Cài đặt > Bảo mật và quyền riêng tư) vì nó chặn lệnh qua cáp USB.
    - Cắm cáp, mở khoá màn hình, bấm 'Cho phép' ở hộp thoại 'Cho phép gỡ lỗi USB?'.
    - Không dùng cáp: Tuỳ chọn nhà phát triển > 'Gỡ lỗi không dây' > 'Ghép nối thiết bị bằng mã ghép nối', rồi chạy:
        python s25_mirror.py --pair <IP:cổng> <mã 6 số>""")
    usb_hint()


def pick_device(devices: list, prefer_wifi: bool, serial: Optional[str] = None) -> Optional[Device]:
    ready = [d for d in devices if d.state == "device"]
    if serial:
        return next((d for d in ready if d.serial == serial), None)
    ready.sort(key=lambda d: (d.is_s25u, d.is_network == prefer_wifi), reverse=True)
    return ready[0] if ready else None


def connect_device(adb: Adb, args) -> Device:
    info("Khởi động ADB server...")
    adb.run("start-server", timeout=30)
    if args.pair:
        pair_wireless(adb, args.pair[0], args.pair[1])
    if args.connect:
        if adb.connect(args.connect) and adb.wait_ready(args.connect):
            remember_address(args.connect)
            ok(f"Đã kết nối {args.connect}")
        else:
            warn(f"Không kết nối được {args.connect}")

    hinted = unauthorized_told = False
    next_network_try = 0.0
    while True:
        devices = adb.devices()
        if any(d.state == "unauthorized" for d in devices) and not unauthorized_told:
            warn("Điện thoại chưa cho phép máy tính này: mở khoá màn hình và bấm 'Cho phép' "
                 "(nên tick 'Luôn cho phép từ máy tính này').")
            unauthorized_told = True

        dev = pick_device(devices, prefer_wifi=args.wifi, serial=args.serial)
        if dev:
            if args.wifi and not dev.is_network:
                wifi_dev = enable_wifi(adb, dev)
                if wifi_dev:
                    return wifi_dev
                warn("Tiếp tục qua USB.")
            if not dev.is_s25u:
                warn(f"Thiết bị '{dev.model or dev.serial}' không phải S25 Ultra, vẫn tiếp tục với thiết bị này.")
            return dev

        if time.time() >= next_network_try:
            next_network_try = time.time() + 15
            if try_network(adb):
                continue
        if not hinted:
            print_wait_hint()
            hinted = True
        time.sleep(2)


def describe(adb: Adb, dev: Device) -> None:
    out = adb.shell(dev.serial, "getprop ro.product.model; getprop ro.build.version.release; wm size")
    lines = [s.strip() for s in out.splitlines() if s.strip()]
    model = lines[0] if lines else dev.model
    android = lines[1] if len(lines) > 1 else "?"
    sizes = ", ".join(s for s in lines[2:] if "size" in s.lower())
    ok(f"Đã kết nối: {model} (Android {android}) qua {'Wi-Fi' if dev.is_network else 'USB'} - {sizes}")


# ----------------------------------------------------------------------------- scrcpy
def build_scrcpy_cmd(tools: Tools, dev: Device, args, codec: str, keyboard: Optional[str], audio: bool) -> list:
    usb = not dev.is_network
    max_size, bitrate = PROFILES[args.quality]["usb" if usb else "wifi"]
    if args.max_size is not None:
        max_size = args.max_size
    bitrate = args.bitrate or bitrate
    fps = args.fps or (120 if usb else 60)  # S25 Ultra có màn 120 Hz

    cmd = [
        tools.scrcpy,
        f"--serial={dev.serial}",
        f"--window-title={args.title}",
        f"--video-codec={codec}",
        f"--video-bit-rate={bitrate}",
        f"--max-fps={fps}",
        "--disable-screensaver",
    ]
    if max_size:
        cmd.append(f"--max-size={max_size}")
    if keyboard:
        cmd.append(f"--keyboard={keyboard}")
    if not audio:
        cmd.append("--no-audio")
    if usb:
        cmd.append("--stay-awake")
    if args.screen_off:
        cmd.append("--turn-screen-off")
    if args.top:
        cmd.append("--always-on-top")
    if args.fullscreen:
        cmd.append("--fullscreen")
    if args.show_fps:
        cmd.append("--print-fps")
    if args.power_off_on_close:
        cmd.append("--power-off-on-close")
    return cmd + list(args.extra)


def run_scrcpy(tools: Tools, dev: Device, args) -> int:
    codec = args.codec or ("h264" if not dev.is_network else "h265")
    keyboard = args.keyboard if tools.version >= MIN_SCRCPY else None
    audio = not args.no_audio
    env = dict(os.environ, ADB=tools.adb)

    for _ in range(4):
        cmd = build_scrcpy_cmd(tools, dev, args, codec, keyboard, audio)
        info("scrcpy " + " ".join(cmd[1:]))
        start = time.time()
        log = []
        try:
            # stdin=DEVNULL: scrcpy >= 4.0 có thể chờ Enter khi lỗi, không để nó treo script.
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="replace", env=env, bufsize=1)
        except OSError as e:
            fail(f"Không chạy được scrcpy: {e}")
            return 1
        try:
            for line in p.stdout:
                print("    | " + line.rstrip(), flush=True)
                log.append(line)
                low = line.lower()
                # Bàn phím UHID hỏng ngay lúc đầu thì dừng lại để chạy chế độ sdk.
                if keyboard == "uhid" and "uhid" in low and "error" in low and time.time() - start < 20:
                    p.terminate()
                    break
            p.wait()
        except KeyboardInterrupt:
            p.terminate()
            p.wait()
            return 0

        rc = p.returncode
        if rc in (0, EXIT_DISCONNECTED):
            return rc
        text = "".join(log).lower()
        quick = time.time() - start < 20
        if keyboard == "uhid" and "uhid" in text:
            warn("Bàn phím UHID không dùng được trên máy này, chuyển sang --keyboard=sdk.")
            keyboard = "sdk"
        elif codec != "h264" and quick:
            warn(f"Codec {codec} lỗi, thử lại với h264.")
            codec = "h264"
        elif audio and "audio" in text:
            warn("Âm thanh lỗi, thử lại không có âm thanh.")
            audio = False
        elif keyboard == "uhid" and quick:
            keyboard = "sdk"
        else:
            return rc
    return 1


# ----------------------------------------------------------------------------- CLI
def parse_args(argv: list):
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]

    ap = argparse.ArgumentParser(
        description="Chiếu màn hình và điều khiển Galaxy S25 Ultra bằng scrcpy + ADB.",
        epilog="Tham số sau '--' được chuyển thẳng cho scrcpy, ví dụ: s25_mirror.py -- --record=video.mp4",
    )
    ap.add_argument("--wifi", action="store_true",
                    help="dùng Wi-Fi: nếu đang cắm USB thì tự bật ADB Wi-Fi (cổng 5555) để rút cáp")
    ap.add_argument("--connect", metavar="IP:PORT", help="kết nối ADB qua Wi-Fi tới địa chỉ này")
    ap.add_argument("--pair", nargs=2, metavar=("IP:PORT", "MA"),
                    help="ghép nối Gỡ lỗi không dây (Android 11+) bằng mã 6 số")
    ap.add_argument("--serial", help="chọn đúng thiết bị theo serial (xem --list)")
    ap.add_argument("--quality", choices=PROFILES, default="balanced",
                    help="high = gốc/nét nhất, balanced = FHD+ (mặc định), fast = trễ thấp nhất")
    ap.add_argument("--max-size", type=int, help="cạnh dài tối đa (px), 0 = gốc. Ghi đè --quality")
    ap.add_argument("--bitrate", help="bit-rate video, ví dụ 20M. Ghi đè --quality")
    ap.add_argument("--fps", type=int, help="FPS tối đa (mặc định USB 120, Wi-Fi 60)")
    ap.add_argument("--codec", choices=("h264", "h265", "av1"),
                    help="codec video (mặc định USB h264, Wi-Fi h265)")
    ap.add_argument("--keyboard", choices=("uhid", "sdk", "aoa"), default="uhid",
                    help="cách truyền phím: uhid = giả lập bàn phím vật lý (mặc định), sdk = sự kiện Android")
    ap.add_argument("--no-audio", action="store_true", help="không chuyển âm thanh điện thoại sang máy tính")
    ap.add_argument("--screen-off", action="store_true", help="tắt màn hình điện thoại khi đang chiếu (tiết kiệm pin)")
    ap.add_argument("--top", action="store_true", help="cửa sổ luôn nằm trên cùng")
    ap.add_argument("--fullscreen", action="store_true", help="mở toàn màn hình")
    ap.add_argument("--show-fps", action="store_true", help="in FPS ra console")
    ap.add_argument("--power-off-on-close", action="store_true", help="tắt màn hình điện thoại khi đóng cửa sổ")
    ap.add_argument("--title", default="Galaxy S25 Ultra", help="tiêu đề cửa sổ")
    ap.add_argument("--no-reconnect", action="store_true", help="không tự nối lại khi mất kết nối")
    ap.add_argument("--list", action="store_true", help="liệt kê thiết bị ADB rồi thoát")
    ap.add_argument("--setup", action="store_true", help="chỉ kiểm tra/cài scrcpy rồi thoát")
    ap.add_argument("--update", action="store_true", help="tải lại bản scrcpy mới nhất")
    ap.add_argument("-y", "--yes", action="store_true", help="không hỏi khi tải scrcpy")
    args = ap.parse_args(argv)
    args.extra = extra
    return args


def main(argv: Optional[list] = None) -> int:
    _setup_console()
    args = parse_args(sys.argv[1:] if argv is None else argv)

    tools = None if args.update else find_tools()
    if tools is None:
        if not args.update:
            warn("Chưa tìm thấy scrcpy/adb trên máy.")
        tools = install_scrcpy(args.yes)
        if tools is None:
            fail("Chưa có scrcpy. Cách khác: winget install --exact Genymobile.scrcpy")
            return 1
    ver = ".".join(map(str, tools.version))
    ok(f"scrcpy {ver}: {tools.scrcpy}")
    if tools.version < MIN_SCRCPY:
        warn(f"scrcpy {ver} đã cũ (cần >= 2.4 cho bàn phím UHID). Chạy với --update để nâng cấp.")
    if args.setup:
        return 0

    adb = Adb(tools.adb)
    if args.list:
        adb.run("start-server", timeout=30)
        try_network(adb, quiet=True)
        devices = adb.devices()
        for d in devices:
            mark = "  <- S25 Ultra" if d.is_s25u else ""
            print(f"    {d.state:<13} {d.label}{mark}")
        if not devices:
            print("    (không có thiết bị nào)")
        return 0

    try:
        while True:
            dev = connect_device(adb, args)
            describe(adb, dev)
            info("Mở cửa sổ chiếu. Chuột trái = chạm, kéo = vuốt, chuột phải = Back, chuột giữa = Home.")
            rc = run_scrcpy(tools, dev, args)
            if rc == EXIT_DISCONNECTED and not args.no_reconnect:
                warn("Mất kết nối với điện thoại, đang chờ kết nối lại... (Ctrl+C để thoát)")
                time.sleep(2)
                continue
            return rc
    except KeyboardInterrupt:
        print()
        info("Đã thoát.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
