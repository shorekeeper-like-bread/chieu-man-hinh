"""
ui_kit.py - Bộ widget nhỏ vẽ trên tkinter Canvas (bo góc mịn, sáng/tối theo Windows, dùng được bằng bàn phím).
Không cần cài thư viện: ảnh góc bo được tạo bằng PNG thuần Python.
"""
from __future__ import annotations

import base64
import struct
import tkinter as tk
import tkinter.font
import zlib

import win_native as win

DARK = {
    "bg": "#14181C", "card": "#1D2329", "well": "#262D34", "line": "#323B44", "hover": "#2E3740",
    "ink": "#E8EDF1", "muted": "#9BA8B3", "accent": "#43C998", "accent_hover": "#5AD6A8", "on_accent": "#08251A",
    "seg": "#3D4955", "warn": "#E9B454", "error": "#F08A7E", "knob": "#FFFFFF",
}
LIGHT = {
    "bg": "#EDF0F3", "card": "#FFFFFF", "well": "#DFE5EA", "line": "#D3DAE0", "hover": "#D2DAE1",
    "ink": "#17212B", "muted": "#586773", "accent": "#0B7A57", "accent_hover": "#096749", "on_accent": "#FFFFFF",
    "seg": "#FFFFFF", "warn": "#8A5A00", "error": "#B3352A", "knob": "#FFFFFF",
}
C = dict(DARK)
ICON = {
    "volume": "", "mute": "", "back": "", "home": "", "recent": "",
    "fps": "\uEC4A", "game": "", "rotate": "", "dark": "", "full": "", "close": "",
}
_scale = 1.0
_discs: dict = {}


def setup(root: tk.Tk) -> None:
    global _scale
    _scale = root.winfo_fpixels("1i") / 96
    C.update(DARK if win.system_uses_dark_theme() else LIGHT)


def px(v: float) -> int:
    return int(round(v * _scale))


def font(size: int = 10, weight: str = "normal", family: str = "Segoe UI Variable Text") -> tuple:
    return family, size, weight


def title_font(size: int) -> tuple:
    return "Segoe UI Variable Display", size, "bold"


def icon_font(size: int = 12) -> tuple:
    return "Segoe Fluent Icons", size


# ----------------------------------------------------------------------------- hình bo góc mịn
def png(width: int, height: int, pixel) -> bytes:
    """PNG RGBA từ hàm pixel(x, y) -> (r, g, b, a)."""
    raw = b"".join(b"\0" + bytes(v for x in range(width) for v in pixel(x, y)) for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _rgb(color: str) -> tuple:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def disc(d: int, color: str) -> tk.PhotoImage:
    if (d, color) not in _discs:
        rgb, r = _rgb(color), d / 2

        def pixel(x, y):
            dist = ((x + 0.5 - r) ** 2 + (y + 0.5 - r) ** 2) ** 0.5
            return (*rgb, int(255 * max(0.0, min(1.0, r - dist + 0.5))))
        _discs[d, color] = tk.PhotoImage(data=base64.b64encode(png(d, d, pixel)), format="png")
    return _discs[d, color]


def round_rect(cv: tk.Canvas, x0, y0, x1, y1, r, color, tags=()) -> None:
    x0, y0, x1, y1 = (int(round(v)) for v in (x0, y0, x1, y1))
    r = max(1, int(min(r, (x1 - x0) / 2, (y1 - y0) / 2)))
    img = disc(2 * r, color)
    for x in (x0, x1 - 2 * r):
        for y in (y0, y1 - 2 * r):
            cv.create_image(x, y, image=img, anchor="nw", tags=tags)
    cv.create_rectangle(x0 + r, y0, x1 - r, y1, fill=color, width=0, tags=tags)
    cv.create_rectangle(x0, y0 + r, x1, y1 - r, fill=color, width=0, tags=tags)


def outlined(cv, x0, y0, x1, y1, r, fill, line, width=1, tags=()) -> None:
    round_rect(cv, x0, y0, x1, y1, r, line, tags)
    round_rect(cv, x0 + width, y0 + width, x1 - width, y1 - width, r - width, fill, tags)


# ----------------------------------------------------------------------------- widget
class Control(tk.Canvas):
    """Nền chung: vẽ lại khi rê chuột, khi nhận tiêu điểm bàn phím, khi bị tắt."""

    def __init__(self, parent, width, height, bg=None, focusable=True, cursor="hand2"):
        super().__init__(parent, width=width, height=height, bg=bg or parent["bg"], highlightthickness=0,
                         bd=0, takefocus=focusable, cursor=cursor)
        self.w, self.h = width, height
        self.hover = self.focused = False
        self.enabled = True
        self.bind("<Enter>", lambda e: self._flag("hover", True))
        self.bind("<Leave>", lambda e: self._flag("hover", False))
        self.bind("<FocusIn>", lambda e: self._flag("focused", True))
        self.bind("<FocusOut>", lambda e: self._flag("focused", False))

    def _flag(self, name, value):
        setattr(self, name, value)
        self.redraw()

    def redraw(self):
        self.delete("all")
        self.paint()

    def paint(self):
        raise NotImplementedError


class Button(Control):
    def __init__(self, parent, text, command, kind="plain", width=None, **kw):
        self.text, self.command, self.kind = text, command, kind
        self.font = font(10, "bold" if kind == "primary" else "normal")
        if width is None:
            width = tk.font.Font(font=self.font).measure(text) + px(32)
        super().__init__(parent, width, px(36), **kw)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<space>", lambda e: self._run())
        self.bind("<Return>", lambda e: self._run())
        self.redraw()

    def configure_text(self, text, kind=None):
        kind = kind or self.kind
        if (text, kind) != (self.text, self.kind):
            self.text, self.kind = text, kind
            self.font = font(10, "bold" if kind == "primary" else "normal")
            self.w = tk.font.Font(font=self.font).measure(text) + px(32)
            self.configure(width=self.w)
            self.redraw()

    def _release(self, e):
        if 0 <= e.x <= self.w and 0 <= e.y <= self.h:
            self._run()

    def _run(self):
        if self.enabled:
            self.command()

    def paint(self):
        if self.kind == "primary":
            fill, ink = C["accent_hover" if self.hover else "accent"], C["on_accent"]
        else:
            fill, ink = C["hover" if self.hover else "well"], C["ink"]
        if self.focused:
            outlined(self, 0, 0, self.w, self.h, px(8), self["bg"], C["ink"], px(2))
            round_rect(self, px(3), px(3), self.w - px(3), self.h - px(3), px(6), fill)
        else:
            round_rect(self, 0, 0, self.w, self.h, px(8), fill)
        self.create_text(self.w / 2, self.h / 2, text=self.text, fill=ink, font=self.font)


class IconButton(Control):
    def __init__(self, parent, icon, tip, command, size=36, **kw):
        super().__init__(parent, px(size), px(size), **kw)
        self.icon, self.command, self.active = icon, command, False
        self.bind("<ButtonRelease-1>", lambda e: self.command())
        self.bind("<space>", lambda e: self.command())
        self.bind("<Return>", lambda e: self.command())
        self.tip = Tooltip(self, tip)
        self.redraw()

    def show(self, icon=None, active=None, tip=None):
        new = (icon or self.icon, self.active if active is None else active)
        if tip:
            self.tip.text = tip
        if new != (self.icon, self.active):
            self.icon, self.active = new
            self.redraw()

    def paint(self):
        if self.hover or self.focused:
            round_rect(self, 0, 0, self.w, self.h, px(8), C["hover"])
        color = C["warn"] if self.active else C["ink"]
        self.create_text(self.w / 2, self.h / 2, text=ICON[self.icon], fill=color, font=icon_font(12))


class Slider(Control):
    """Thanh trượt 0..100. Kéo, bấm, phím mũi tên; cuộn chuột nếu wheel=True."""

    def __init__(self, parent, length, command, vertical=False, wheel=False, **kw):
        self.vertical, self.command, self.value, self.dim, self.dragging = vertical, command, 0, False, False
        thick = px(28)
        super().__init__(parent, thick if vertical else length, length if vertical else thick, **kw)
        self.pad = px(9)
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "dragging", False))
        for keys, step in ((("<Right>", "<Up>"), 5), (("<Left>", "<Down>"), -5)):
            for k in keys:
                self.bind(k, lambda e, s=step: self._user(self.value + s))
        if wheel:
            self.bind("<MouseWheel>", lambda e: self._user(self.value + (4 if e.delta > 0 else -4)))
        self.redraw()

    def _drag(self, e):
        self.dragging = True
        span = (self.h if self.vertical else self.w) - 2 * self.pad
        pos = (self.h - self.pad - e.y) if self.vertical else (e.x - self.pad)
        self._user(round(100 * pos / span))

    def _user(self, value):
        value = max(0, min(100, int(value)))
        if value != self.value or self.dim:
            self.set(value, False)
            self.command(value)

    def set(self, value, dim=False):
        if (value, dim) != (self.value, self.dim):
            self.value, self.dim = value, dim
            self.redraw()

    def paint(self):
        t, p = px(4), self.pad
        on = C["muted"] if self.dim else C["accent"]
        if self.vertical:
            mid, span = self.w / 2, self.h - 2 * p
            at = self.h - p - span * self.value / 100
            round_rect(self, mid - t / 2, p, mid + t / 2, self.h - p, t / 2, C["line"])
            if self.value:
                round_rect(self, mid - t / 2, at, mid + t / 2, self.h - p, t / 2, on)
            cx, cy = mid, at
        else:
            mid, span = self.h / 2, self.w - 2 * p
            at = p + span * self.value / 100
            round_rect(self, p, mid - t / 2, self.w - p, mid + t / 2, t / 2, C["line"])
            if self.value:
                round_rect(self, p, mid - t / 2, at, mid + t / 2, t / 2, on)
            cx, cy = at, mid
        if self.focused:
            self.create_image(cx, cy, image=disc(px(18), C["ink"]))
        self.create_image(cx, cy, image=disc(px(16 if self.hover else 14), on))
        self.create_image(cx, cy, image=disc(px(6), C["knob"]))


class Toggle(Control):
    def __init__(self, parent, text, command, width, **kw):
        self.text, self.command, self.on = text, command, False
        super().__init__(parent, width, px(26), **kw)
        for seq in ("<ButtonRelease-1>", "<space>", "<Return>"):
            self.bind(seq, lambda e: self.command(not self.on))
        self.redraw()

    def set(self, on):
        if on != self.on:
            self.on = on
            self.redraw()

    def paint(self):
        w, h = px(36), px(20)
        y = (self.h - h) / 2
        if self.focused:
            outlined(self, 0, y - px(2), w + px(4), y + h + px(2), h, self["bg"], C["ink"], px(1))
        track = C["accent"] if self.on else C["line"]
        round_rect(self, px(2), y, w + px(2), y + h, h / 2, track)
        x = w + px(2) - h / 2 if self.on else px(2) + h / 2
        self.create_image(x, self.h / 2, image=disc(px(14), C["knob"]))
        self.create_text(w + px(14), self.h / 2, text=self.text, anchor="w", fill=C["ink"], font=font(10))


class Segmented(Control):
    def __init__(self, parent, options, command, width, **kw):
        self.options, self.command, self.value = options, command, None
        super().__init__(parent, width, px(32), **kw)
        self.bind("<ButtonRelease-1>", self._pick)
        self.bind("<Right>", lambda e: self._step(1))
        self.bind("<Left>", lambda e: self._step(-1))
        self.redraw()

    def _pick(self, e):
        i = int(e.x / (self.w / len(self.options)))
        if 0 <= i < len(self.options):
            self.command(self.options[i][0])

    def _step(self, d):
        keys = [k for k, _ in self.options]
        self.command(keys[(keys.index(self.value) + d) % len(keys)])

    def set(self, value):
        if value != self.value:
            self.value = value
            self.redraw()

    def paint(self):
        round_rect(self, 0, 0, self.w, self.h, px(8), C["ink"] if self.focused else C["well"])
        if self.focused:
            round_rect(self, px(1), px(1), self.w - px(1), self.h - px(1), px(7), C["well"])
        step = self.w / len(self.options)
        for i, (key, label) in enumerate(self.options):
            on = key == self.value
            if on:
                outlined(self, i * step + px(3), px(3), (i + 1) * step - px(3), self.h - px(3), px(6),
                         C["seg"], C["line"], 1)
            self.create_text((i + 0.5) * step, self.h / 2, text=label, fill=C["ink"] if on else C["muted"],
                             font=font(10, "bold" if on else "normal"))


class Field(tk.Frame):
    """Ô nhập có nhãn."""

    def __init__(self, parent, label, hint, width):
        super().__init__(parent, bg=parent["bg"])
        tk.Label(self, text=label, bg=self["bg"], fg=C["muted"], font=font(9)).pack(anchor="w")
        box = tk.Frame(self, bg=C["line"], padx=1, pady=1)
        box.pack(fill="x", pady=(px(4), 0))
        self.entry = tk.Entry(box, bg=C["well"], fg=C["ink"], insertbackground=C["ink"], relief="flat",
                              font=font(11), width=width, bd=px(6))
        self.entry.pack(fill="x")
        self.entry.bind("<FocusIn>", lambda e: box.configure(bg=C["accent"]))
        self.entry.bind("<FocusOut>", lambda e: box.configure(bg=C["line"]))
        tk.Label(self, text=hint, bg=self["bg"], fg=C["muted"], font=font(9)).pack(anchor="w", pady=(px(2), 0))

    def get(self):
        return self.entry.get().strip()


class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text, self.job, self.win = widget, text, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<Button-1>", self._leave, add="+")
        widget.bind("<Destroy>", self._leave, add="+")

    def _enter(self, _):
        self.job = self.widget.after(450, self._show)

    def _leave(self, _):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.win:
            self.win.destroy()
            self.win = None

    def _show(self):
        self.job = None
        self.win = t = tk.Toplevel(self.widget)
        t.withdraw()
        t.overrideredirect(True)
        t.attributes("-topmost", True)
        tk.Label(t, text=self.text, bg=C["ink"], fg=C["bg"], font=font(9), padx=px(8), pady=px(4)).pack()
        t.update_idletasks()
        x = self.widget.winfo_rootx() - t.winfo_reqwidth() - px(8)
        y = self.widget.winfo_rooty() + (self.widget.winfo_height() - t.winfo_reqheight()) // 2
        if x < 0:
            x = self.widget.winfo_rootx() + self.widget.winfo_width() + px(8)
        t.geometry(f"+{x}+{y}")
        win.make_tool_window(win.root_hwnd(t.winfo_id()))
        t.deiconify()
