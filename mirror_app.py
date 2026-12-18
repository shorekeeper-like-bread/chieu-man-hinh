#!/usr/bin/env python3
"""
mirror_app.py - App chiếu và điều khiển điện thoại / máy tính bảng Android trên laptop Windows 11.

Mở app -> bấm Kết nối ở thẻ thiết bị -> bấm Chiếu màn hình. Mỗi cửa sổ chiếu có một thanh điều khiển
bám cạnh phải với âm lượng riêng trên laptop.
"""
from __future__ import annotations

import ctypes
import re
import sys
import tkinter as tk
import traceback

import game_ui
import mirror_engine as me
import ui_kit as ui
import win_native as win
from ui_kit import C, px

APP_NAME = "Chiếu màn hình"
DOTS = {"muted": "muted", "ok": "accent", "warn": "warn", "error": "error"}
NOTICES = {
    "control": "Máy đang chặn chuột. Bật “Gỡ lỗi USB (Cài đặt bảo mật)” trong Tuỳ chọn nhà phát triển, "
               "khởi động lại máy rồi chiếu lại.",
    "blocked": "Ứng dụng đang mở trên máy không cho chiếu màn hình nên phần hình bị đen. "
               "Mở ứng dụng khác thì vẫn chiếu bình thường.",
    "audio": "Không thu được tiếng. Kiểm tra quyền truy cập micrô trong Cài đặt nhanh của máy rồi chiếu lại.",
}


# ----------------------------------------------------------------------------- thẻ thiết bị
class Card(tk.Canvas):
    HEIGHT, STAGE = 262, 188

    def __init__(self, parent, app: "App", dev: me.Dev):
        super().__init__(parent, height=px(self.HEIGHT), bg=C["bg"], highlightthickness=0, bd=0)
        self.app, self.dev, self.rev, self.drawn = app, dev, -1, None
        eng = app.engine

        self.info = tk.Frame(self, bg=C["card"])
        self.name = tk.Label(self.info, bg=C["card"], fg=C["ink"], font=ui.title_font(14), anchor="w")
        self.name.pack(fill="x")
        self.detail = tk.Label(self.info, bg=C["card"], fg=C["muted"], font=ui.font(9), anchor="w")
        self.detail.pack(fill="x")
        self.status = tk.Label(self.info, bg=C["card"], font=ui.font(10), anchor="w", justify="left")
        self.status.pack(fill="x", pady=(px(10), 0))
        row = tk.Frame(self.info, bg=C["card"])
        row.pack(side="bottom", fill="x")
        self.primary = ui.Button(row, "Kết nối", self._primary, "primary")
        self.primary.pack(side="left")
        self.second = ui.Button(row, "Dùng Wi-Fi", self._second)
        self.third = ui.Button(row, "Ngắt kết nối", lambda: eng.disconnect(dev))

        self.opts = tk.Frame(self, bg=C["card"])
        width = px(330)
        self._caption("Âm lượng trên laptop")
        vol = tk.Frame(self.opts, bg=C["card"])
        vol.pack(fill="x")
        self.mute = ui.IconButton(vol, "volume", "Tắt tiếng", self._mute, 32)
        self.mute.pack(side="left")
        self.slider = ui.Slider(vol, width - px(32 + 44), self._volume)
        self.slider.pack(side="left")
        self.percent = tk.Label(vol, bg=C["card"], fg=C["ink"], font=ui.font(10), width=4, anchor="e")
        self.percent.pack(side="right")
        self._caption("Độ phân giải", 8)
        self.quality = ui.Segmented(self.opts, [("native", "Gốc"), ("balanced", "1920 px"), ("smooth", "1280 px")],
                                    lambda v: eng.update(dev, quality=v), width)
        self.quality.pack(anchor="w")
        self.always = ui.Toggle(self.opts, "Có tiếng cả khi máy tắt tiếng",
                                lambda v: eng.update(dev, always_audio=v), width)
        self.always.pack(anchor="w", pady=(px(10), 0))
        self.dark = ui.Toggle(self.opts, "Tắt màn hình máy khi chiếu",
                              lambda v: eng.update(dev, screen_off=v), width)
        self.dark.pack(anchor="w", pady=(px(4), 0))
        self.hold = ui.Toggle(self.opts, "Giữ 120 Hz khi nóng, cả khi không chiếu",
                              lambda v: eng.update(dev, hold_hz=v), width)
        self.bind("<Configure>", lambda e: self._layout())
        self.refresh()

    def _caption(self, text, top=0):
        tk.Label(self.opts, text=text, bg=C["card"], fg=C["muted"], font=ui.font(9)).pack(
            anchor="w", pady=(px(top), px(3)))

    # ---- hành động
    def _primary(self):
        eng, dev = self.app.engine, self.dev
        if dev.state == me.OFF:
            eng.connect(dev)
        elif dev.state == me.READY:
            eng.start_mirror(dev)
        else:
            eng.stop_mirror(dev)  # cũng là "Huỷ" khi đang tìm

    def _second(self):
        if self.dev.state == me.OFF:
            self.app.show_guide()
        else:
            self.app.engine.go_wifi(self.dev)

    def _mute(self):
        self.app.engine.update(self.dev, muted=not self.dev.cfg["muted"])

    def _volume(self, v):
        self.app.engine.update(self.dev, volume=v, muted=False)

    # ---- vẽ
    def refresh(self):
        dev, cfg = self.dev, self.dev.cfg
        if self.rev == dev.rev:
            return
        self.rev = dev.rev
        self.name.configure(text=cfg["name"])
        bits = [cfg["model"], f"Android {cfg['android']}" if cfg["android"] else ""]
        self.detail.configure(text="  ·  ".join(b for b in bits if b) or "Chưa kết nối lần nào")

        message, tone = dev.message, dev.tone
        if dev.state == me.OFF and not message:
            kinds = set(dev.links.values())
            if kinds:
                message, tone = f"Đã thấy qua {'USB' if 'usb' in kinds else 'Wi-Fi'}, sẵn sàng kết nối", "ok"
            else:
                message = "Chưa kết nối"
        notice = "blocked" if dev.blocked else dev.notice
        if notice:
            message, tone = NOTICES[notice], "warn"
        self.status.configure(text=message, fg=C[DOTS[tone]] if tone != "muted" else C["muted"])

        label, kind = {me.OFF: ("Kết nối", "primary"), me.READY: ("Chiếu màn hình", "primary"),
                       me.CONNECTING: ("Huỷ", "plain"), me.STARTING: ("Huỷ", "plain"),
                       me.MIRRORING: ("Dừng chiếu", "plain")}[dev.state]
        self.primary.configure_text(label, kind)
        for b in (self.second, self.third):
            b.pack_forget()
        if dev.state == me.READY:
            if dev.link_kind == "USB":
                self.second.configure_text("Dùng Wi-Fi")
                self.second.pack(side="left", padx=(px(8), 0))
            self.third.pack(side="left", padx=(px(8), 0))
        elif dev.state == me.OFF and dev.need_help:
            self.second.configure_text("Cách kết nối")
            self.second.pack(side="left", padx=(px(8), 0))

        muted = cfg["muted"]
        self.mute.show("mute" if muted else "volume", muted, "Bật tiếng" if muted else "Tắt tiếng")
        self.slider.set(cfg["volume"], muted)
        self.percent.configure(text="Tắt" if muted else f"{cfg['volume']}%")
        self.quality.set(cfg["quality"])
        self.always.set(cfg["always_audio"])
        self.dark.set(cfg["screen_off"])
        self.hold.set(cfg["hold_hz"])
        if cfg["brand"] in me.XIAOMI:
            self.hold.pack(anchor="w", pady=(px(4), 0))
        self._layout()

    def _layout(self):
        w, h = self.winfo_width(), px(self.HEIGHT)
        if w < 50:
            return
        dev, cfg = self.dev, self.dev.cfg
        live = dev.state == me.MIRRORING
        key = (w, live, dev.state, str(cfg["size"]), cfg["kind"])
        pad, stage, opt_w = px(20), px(self.STAGE), px(330)
        info_w = w - stage - opt_w - pad * 3
        self.status.configure(wraplength=max(120, info_w))
        if key == self.drawn:
            return
        self.drawn = key
        self.delete("all")
        ui.outlined(self, 0, 0, w, h, px(12), C["card"], C["accent"] if live else C["line"], px(2) if live else 1)
        self._silhouette(pad, pad, stage - pad, h - 2 * pad, live)
        self.create_window(stage + pad, pad, window=self.info, anchor="nw", width=info_w, height=h - 2 * pad)
        self.create_window(w - pad, pad, window=self.opts, anchor="ne", width=opt_w, height=h - 2 * pad)

    def _silhouette(self, x, y, w, h, live):
        """Khung máy vẽ đúng tỉ lệ màn hình thật, kèm độ phân giải đang nhớ."""
        cfg = self.dev.cfg
        size = cfg["size"]
        a, b = size or ((1440, 3120) if cfg["kind"] == "phone" else (2136, 3200))
        dw, dh = (max(a, b), min(a, b)) if cfg["kind"] == "tablet" else (min(a, b), max(a, b))
        k = min(w / dw, h / dh)
        sw, sh = dw * k, dh * k
        x0, y0 = x + (w - sw) / 2, y + (h - sh) / 2
        on = self.dev.state in (me.READY, me.STARTING, me.MIRRORING)
        ui.outlined(self, x0, y0, x0 + sw, y0 + sh, px(9), C["well"], C["accent"] if on else C["muted"], px(2))
        if size:
            sep = "\n×\n" if cfg["kind"] == "phone" else " × "
            text = f"{dw}{sep}{dh}"
        else:
            text = "?"
        self.create_text(x0 + sw / 2, y0 + sh / 2, text=text, justify="center", fill=C["ink"] if size else C["muted"],
                         font=ui.font(10, "bold" if live else "normal"))


# ----------------------------------------------------------------------------- thanh điều khiển
class Banner(tk.Toplevel):
    """Dòng giải thích đặt ngay trên cửa sổ chiếu, khi hình bị đen vì ứng dụng cấm chiếu."""

    def __init__(self, parent, text: str):
        super().__init__(parent, bg=C["card"])
        self.withdraw()
        self.overrideredirect(True)
        self.label = tk.Label(self, text=text, bg=C["card"], fg=C["ink"], font=ui.font(10), justify="left",
                              padx=px(16), pady=px(12))
        self.label.pack()
        self.shown, self.wrap = False, 0
        self.update_idletasks()
        self.hwnd = win.root_hwnd(self.winfo_id())

    def follow(self, hwnd):
        if not hwnd:
            if self.shown:
                self.shown = False
                self.withdraw()
            return
        r = win.client_rect(hwnd)
        wrap = max(px(120), min(px(420), r.w - px(64)))
        if wrap != self.wrap:
            self.wrap = wrap
            self.label.configure(wraplength=wrap)
            self.update_idletasks()
        x, y = r.x + (r.w - self.winfo_reqwidth()) // 2, r.y + (r.h - self.winfo_reqheight()) // 2
        if not self.shown:
            self.shown = True
            win.make_tool_window(self.hwnd)
            self.geometry(f"+{x}+{y}")
            self.deiconify()
            win.make_tool_window(self.hwnd)
        win.place_above(self.hwnd, hwnd, x, y)


class FpsBadge(tk.Toplevel):
    """Số khung hình mỗi giây ở góc trên trái hình chiếu. Chỉ để nhìn, chuột bấm xuyên qua."""

    def __init__(self, parent):
        super().__init__(parent, bg="#101418")
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-alpha", .75)
        self.label = tk.Label(self, bg="#101418", fg="#5AD6A8", font=ui.font(9, "bold"), width=8, pady=px(1))
        self.label.pack()
        self.text = ""
        self.update_idletasks()
        self.hwnd = win.root_hwnd(self.winfo_id())

    def follow(self, hwnd, top, fps) -> int:
        """Đặt trên cửa sổ `top`. Trả về cửa sổ trên cùng."""
        if fps is None:
            self.withdraw()
            return top
        if self.text != f"{fps} FPS":
            self.text = f"{fps} FPS"
            self.label.configure(text=self.text)
        if not self.winfo_viewable():
            self.deiconify()
            win.click_through(self.hwnd)
        r = win.client_rect(hwnd)
        win.place_above(self.hwnd, top, r.x + px(4), r.y + px(4))
        return self.hwnd


class ControlBar(tk.Toplevel):
    """Bám cạnh cửa sổ chiếu: âm lượng riêng trên laptop, Back/Home/Đa nhiệm, xoay, toàn màn hình."""

    def __init__(self, app: "App", dev: me.Dev):
        super().__init__(app.root, bg=C["card"])
        self.withdraw()
        self.overrideredirect(True)
        self.app, self.dev, self.rev, self.pos, self.screen_dark = app, dev, -1, None, dev.cfg["screen_off"]
        box = tk.Frame(self, bg=C["card"], padx=px(6), pady=px(10))
        box.pack()
        self.percent = tk.Label(box, bg=C["card"], fg=C["ink"], font=ui.font(9), width=4)
        self.percent.pack()
        self.slider = ui.Slider(box, px(130), self._volume, vertical=True, wheel=True, focusable=False)
        self.slider.pack(pady=px(2))
        self.mute = self._button(box, "volume", "Tắt tiếng", self._mute)
        self._gap(box)
        self._button(box, "back", "Quay lại (Alt+B)", lambda: self._key("b"))
        self._button(box, "home", "Màn hình chính (Alt+H)", lambda: self._key("h"))
        self._button(box, "recent", "Ứng dụng gần đây (Alt+S)", lambda: self._key("s"))
        self._gap(box)
        self._button(box, "rotate", "Xoay màn hình máy (Alt+R)", lambda: self._key("r"))
        self._button(box, "full", "Toàn màn hình (Alt+F)", lambda: self._key("f"))
        self.dark = self._button(box, "dark", "", self._dark)
        self.fps = self._button(box, "fps", "Hiện số FPS trên hình",
                                lambda: app.engine.update(dev, fps=not dev.cfg["fps"]))
        self._gap(box)
        self.game = None  # chế độ chơi game, chỉ tồn tại khi người dùng bật
        self.game_button = self._button(box, "game", "", self._game)
        self._gap(box)
        self._button(box, "close", "Dừng chiếu", lambda: app.engine.stop_mirror(dev))
        self._show_game()
        self.update_idletasks()
        self.banner = Banner(self, NOTICES["blocked"])
        self.badge = FpsBadge(self)
        self.hwnd = win.root_hwnd(self.winfo_id())
        self.size = self.winfo_reqwidth(), self.winfo_reqheight()
        win.make_tool_window(self.hwnd)
        self.refresh()

    def _button(self, box, icon, tip, command):
        b = ui.IconButton(box, icon, tip, command, 38, focusable=False)
        b.pack(pady=px(1))
        return b

    def _gap(self, box):
        tk.Frame(box, bg=C["line"], height=1, width=px(28)).pack(pady=px(6))

    def _key(self, key, shift=False):
        return bool(self.dev.hwnd) and win.send_shortcut(self.dev.hwnd, key, shift)

    def _dark(self):
        if self._key("o", shift=self.screen_dark):
            self.screen_dark = not self.screen_dark
            self.dev.cfg["screen_off"] = self.screen_dark  # nhớ cho lần chiếu sau; đổi ngay nên không cần mở lại hình
            self.app.engine.store.dirty = True
            self.dev.rev += 1

    def _game(self):
        if self.game:
            self.game.close()
            self.game = None
        elif self.dev.hwnd:
            self.game = game_ui.GameMode(self.app.engine, self.dev, self, self._game)
        self._show_game()

    def _show_game(self):
        self.game_button.show(active=bool(self.game), tip="Tắt chế độ chơi game" if self.game
                              else "Chơi game: cài nút và chơi bằng phím, chuột")

    def destroy(self):
        if self.game:
            self._game()
        super().destroy()

    def _mute(self):
        self.app.engine.update(self.dev, muted=not self.dev.cfg["muted"])

    def _volume(self, v):
        self.app.engine.update(self.dev, volume=v, muted=False)

    def refresh(self):
        if self.rev == self.dev.rev:
            return
        self.rev = self.dev.rev
        muted, volume = self.dev.cfg["muted"], self.dev.cfg["volume"]
        self.slider.set(volume, muted)
        self.percent.configure(text="Tắt" if muted else f"{volume}%")
        self.mute.show("mute" if muted else "volume", muted, "Bật tiếng" if muted else "Tắt tiếng")
        self.fps.show(active=self.dev.cfg["fps"], tip="Ẩn số FPS" if self.dev.cfg["fps"] else "Hiện số FPS trên hình")
        self.dark.show(active=self.screen_dark, tip="Bật lại màn hình máy (Alt+Shift+O)" if self.screen_dark
                       else "Tắt màn hình máy, vẫn chiếu (Alt+O)")

    def follow(self):
        self.refresh()
        hwnd = self.dev.hwnd
        if not hwnd or not win.is_window(hwnd) or win.is_minimized(hwnd):
            self.banner.follow(None)
            self.badge.withdraw()
            if self.game:
                self.game.hide()
            return self.hide()
        self.banner.follow(hwnd if self.dev.blocked else None)
        top = self.game.follow(hwnd) if self.game else hwnd
        top = self.badge.follow(hwnd, top, self.dev.fps if self.dev.cfg["fps"] else None)
        frame, (screen, work) = win.frame_rect(hwnd), win.monitor_rects(hwnd)
        w, h = self.size
        if frame.w >= screen.w and frame.h >= screen.h:  # toàn màn hình: chỉ hiện khi chuột sát mép phải
            mx, my = win.cursor_pos()
            near = screen.right - (w + px(24) if self.pos else 3) <= mx <= screen.right
            if not (near and screen.y <= my <= screen.bottom) and not self.slider.dragging:
                return self.hide()
            x, y = screen.right - w - px(8), screen.y + (screen.h - h) // 2
        else:
            gap = px(6)
            if frame.right + gap + w <= work.right:
                x = frame.right + gap
            elif frame.x - gap - w >= work.x:
                x = frame.x - gap - w
            else:
                x = min(frame.right, work.right) - w - gap
            y = max(work.y, min(frame.y, work.bottom - h))
        if not self.pos:
            self.geometry(f"+{x}+{y}")
            self.deiconify()
            win.make_tool_window(self.hwnd)
        self.pos = (x, y)
        win.place_above(self.hwnd, top, x, y)

    def hide(self):
        if self.pos:
            self.pos = None
            self.withdraw()


# ----------------------------------------------------------------------------- hướng dẫn thêm thiết bị
class Guide(tk.Toplevel):
    def __init__(self, app: "App"):
        super().__init__(app.root, bg=C["bg"], padx=px(24), pady=px(20))
        self.withdraw()
        self.app = app
        self.title("Cách kết nối thiết bị")
        self.resizable(False, False)
        self.transient(app.root)
        self.result = None
        cols = tk.Frame(self, bg=C["bg"])
        cols.pack(fill="both")
        left, right = tk.Frame(cols, bg=C["bg"]), tk.Frame(cols, bg=C["bg"])
        left.pack(side="left", anchor="n")
        right.pack(side="left", anchor="n", padx=(px(36), 0))

        self._head(left, "Bằng cáp USB")
        for i, text in enumerate((
            "Mở Tuỳ chọn nhà phát triển bằng cách chạm 7 lần vào dòng phiên bản:\n"
            "Samsung: Cài đặt › Thông tin điện thoại › Thông tin phần mềm › Số hiệu bản tạo.\n"
            "Xiaomi: Cài đặt › Giới thiệu máy tính bảng › Phiên bản hệ điều hành.",
            "Trong Tuỳ chọn nhà phát triển, bật “Gỡ lỗi USB”.",
            "Xiaomi: bật thêm “Gỡ lỗi USB (Cài đặt bảo mật)” rồi khởi động lại máy. Thiếu bước này "
            "thì chỉ xem được, không điều khiển được bằng chuột.",
            "Samsung: nếu không bật được Gỡ lỗi USB, tắt “Trình chặn tự động” trong "
            "Cài đặt › Bảo mật và quyền riêng tư.",
            "Cắm cáp vào laptop, mở khoá máy, bấm “Cho phép”, rồi bấm Kết nối trong app.",
        ), 1):
            row = tk.Frame(left, bg=C["bg"])
            row.pack(anchor="w", pady=(0, px(10)))
            tk.Label(row, text=str(i), bg=C["bg"], fg=C["accent"], font=ui.font(10, "bold"), width=2,
                     anchor="nw").pack(side="left", anchor="n")
            tk.Label(row, text=text, bg=C["bg"], fg=C["ink"], font=ui.font(10), justify="left",
                     wraplength=px(400)).pack(side="left")

        self._head(right, "Không dây, không cần cáp")
        tk.Label(right, text="Máy và laptop dùng chung Wi-Fi. Vào Tuỳ chọn nhà phát triển › Gỡ lỗi không dây › "
                 "Ghép nối thiết bị bằng mã ghép nối, rồi nhập số đang hiện trên máy.", bg=C["bg"], fg=C["ink"],
                 font=ui.font(10), justify="left", wraplength=px(330)).pack(anchor="w", pady=(0, px(12)))
        self.pair_addr = ui.Field(right, "Địa chỉ IP và cổng ghép nối", "Ví dụ 192.168.1.23:41234", 30)
        self.pair_addr.pack(anchor="w", fill="x")
        self.code = ui.Field(right, "Mã ghép nối", "6 chữ số", 30)
        self.code.pack(anchor="w", fill="x", pady=(px(8), px(10)))
        ui.Button(right, "Ghép nối", self._pair, "primary").pack(anchor="w")
        tk.Frame(right, bg=C["line"], height=1).pack(fill="x", pady=px(16))
        self.addr = ui.Field(right, "Đã ghép nối từ trước", "“Địa chỉ IP và cổng” ở màn hình Gỡ lỗi không dây", 30)
        self.addr.pack(anchor="w", fill="x", pady=(0, px(10)))
        ui.Button(right, "Tìm thiết bị", self._connect).pack(anchor="w")
        self.msg = tk.Label(self, bg=C["bg"], fg=C["muted"], font=ui.font(10), justify="left", anchor="w")
        self.msg.pack(fill="x", pady=(px(14), 0))

        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        root = app.root
        x = root.winfo_rootx() + (root.winfo_width() - self.winfo_reqwidth()) // 2
        self.geometry(f"+{max(0, x)}+{max(0, root.winfo_rooty() + px(16))}")
        win.set_dark_titlebar(win.root_hwnd(self.winfo_id()), C["bg"] == ui.DARK["bg"])
        self.deiconify()
        self.focus_set()
        self._poll()

    def _head(self, parent, text):
        tk.Label(parent, text=text, bg=C["bg"], fg=C["ink"], font=ui.title_font(13)).pack(anchor="w", pady=(0, px(10)))

    def _say(self, text, color="muted"):
        self.msg.configure(text=text, fg=C[color])

    def _done(self, ok, text):
        self.result = (text, "accent" if ok else "error")  # gọi từ luồng nền, _poll sẽ hiển thị

    def _poll(self):
        if self.result:
            self._say(*self.result)
            self.result = None
        self.after(150, self._poll)

    def _pair(self):
        addr, code = self.pair_addr.get(), self.code.get().replace(" ", "")
        if not re.fullmatch(r"\d+(\.\d+){3}:\d+", addr):
            self._say("Địa chỉ ghép nối cần đủ IP và cổng, ví dụ 192.168.1.23:41234.", "error")
        elif not re.fullmatch(r"\d{6}", code):
            self._say("Mã ghép nối gồm 6 chữ số.", "error")
        elif self.app.engine.adb:
            self._say("Đang ghép nối…")
            self.app.engine.pair(addr, code, self._done)

    def _connect(self):
        addr = self.addr.get()
        if not re.fullmatch(r"\d+(\.\d+){3}(:\d+)?", addr):
            self._say("Nhập địa chỉ IP, ví dụ 192.168.1.23:37865.", "error")
        elif self.app.engine.adb:
            self._say("Đang tìm thiết bị…")
            self.app.engine.connect_address(addr, self._done)


# ----------------------------------------------------------------------------- cửa sổ chính
class App:
    def __init__(self, engine: me.Engine):
        self.engine, self.cards, self.bars, self.guide = engine, {}, {}, None
        self.root = root = tk.Tk()
        root.withdraw()
        ui.setup(root)
        root.title(APP_NAME)
        root.configure(bg=C["bg"])
        root.minsize(px(920), px(400))
        icon = me.core.APP_DIR / "app.ico"
        if icon.exists():
            root.iconbitmap(default=str(icon))

        head = tk.Frame(root, bg=C["bg"], padx=px(24))
        head.pack(fill="x", pady=(px(18), px(14)))
        tk.Label(head, text=APP_NAME, bg=C["bg"], fg=C["ink"], font=ui.title_font(18)).pack(side="left")
        ui.Button(head, "Cách kết nối thiết bị", self.show_guide).pack(side="right")

        self.banner = tk.Frame(root, bg=C["bg"], padx=px(24))
        self.banner_text = tk.Label(self.banner, bg=C["bg"], fg=C["muted"], font=ui.font(10), anchor="w")
        self.banner_text.pack(side="left")
        self.banner_button = ui.Button(self.banner, "Tải scrcpy", engine.install, "primary")

        self.view = tk.Canvas(root, bg=C["bg"], highlightthickness=0, bd=0)
        self.view.pack(fill="both", expand=True, padx=px(24), pady=(0, px(20)))
        self.list = tk.Frame(self.view, bg=C["bg"])
        self.list_id = self.view.create_window(0, 0, window=self.list, anchor="nw")
        self.view.bind("<Configure>", lambda e: self.view.itemconfigure(self.list_id, width=e.width))
        self.list.bind("<Configure>", lambda e: self.view.configure(scrollregion=(0, 0, e.width, e.height)))
        root.bind_all("<MouseWheel>", self._wheel)

        root.protocol("WM_DELETE_WINDOW", self.quit)
        w, h = px(1000), min(px(652), root.winfo_screenheight() - px(90))
        x, y = (root.winfo_screenwidth() - w) // 2, (root.winfo_screenheight() - h) // 2 - px(20)
        root.geometry(f"{w}x{h}+{x}+{max(0, y)}")
        root.update_idletasks()
        hwnd = win.root_hwnd(root.winfo_id())
        win.set_dark_titlebar(hwnd, C["bg"] == ui.DARK["bg"])
        engine.work = win.monitor_rects(hwnd)[1]
        engine.start()
        self._tick()
        self._follow()
        root.deiconify()

    def _wheel(self, e):
        if str(e.widget).startswith(str(self.view)) and self.list.winfo_height() > self.view.winfo_height():
            self.view.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def show_guide(self):
        if self.guide and self.guide.winfo_exists():
            self.guide.lift()
        else:
            self.guide = Guide(self)

    def _tick(self):
        for key, dev in list(self.engine.devs.items()):
            if key not in self.cards:
                self.cards[key] = Card(self.list, self, dev)
                self.cards[key].pack(fill="x", pady=(0, px(14)))
            self.cards[key].refresh()
            if dev.state == me.MIRRORING and key not in self.bars:
                self.bars[key] = ControlBar(self, dev)
            elif dev.state != me.MIRRORING and key in self.bars:
                self.bars.pop(key).destroy()
        status = self.engine.status
        if self.banner_text["text"] != status or bool(self.banner_button.winfo_manager()) != self.engine.needs_setup:
            self.banner_text.configure(text=status)
            if self.engine.needs_setup:
                self.banner_button.pack(side="right")
            else:
                self.banner_button.pack_forget()
            if status:
                self.banner.pack(fill="x", pady=(0, px(12)), before=self.view)
            else:
                self.banner.pack_forget()
        self.root.after(100, self._tick)

    def _follow(self):
        for bar in self.bars.values():
            bar.follow()
        self.root.after(16 if self.bars else 120, self._follow)

    def quit(self):
        self.root.withdraw()
        for bar in self.bars.values():
            if bar.game:
                bar._game()
            bar.withdraw()
        self.root.update()
        self.engine.shutdown()
        self.root.destroy()


def main() -> None:
    win.enable_dpi_awareness()
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ChieuManHinh.App")
    if not win.single_instance("ChieuManHinh.App"):
        existing = win.user32.FindWindowW("TkTopLevel", APP_NAME)
        if existing:
            win.user32.ShowWindow(existing, 9)
            win.user32.SetForegroundWindow(existing)
        return
    app = App(me.Engine())
    app.root.report_callback_exception = lambda *e: log_error(e)
    app.root.mainloop()


def log_error(exc) -> None:
    """Chạy bằng pythonw thì không có console: lỗi được ghi vào logs/app.log."""
    me.Engine._log("app", "".join(traceback.format_exception(*exc)))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error(sys.exc_info())
        ctypes.windll.user32.MessageBoxW(None, "App gặp lỗi khi khởi động. Chi tiết nằm trong logs\\app.log.",
                                         APP_NAME, 0x10)
