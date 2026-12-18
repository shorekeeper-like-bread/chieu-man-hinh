"""
game_ui.py - Nút "Chơi game" trên thanh điều khiển: bật thì hiện màn cài nút, bấm Chơi thì phím và chuột thành cú chạm.

  Setup     lớp phủ mờ trên cửa sổ chiếu để kéo nút, gán phím; khi chơi nó gần như trong suốt và nhận phím/chuột
  Marks     chữ nhỏ ghi phím cạnh từng nút trong lúc chơi, chuột đi xuyên qua
  Panel     hộp lệnh nhỏ ở mép trên cửa sổ chiếu
  GameMode  nối hai thứ trên với game_keys; mỗi ứng dụng trên mỗi máy nhớ một bố cục riêng

Tắt chế độ này thì không có gì của nó chạy trên máy hay trên laptop.
"""
from __future__ import annotations

import copy
import re
import threading
import time
import tkinter as tk

import game_keys as gk
import ui_kit as ui
import win_native as win
from ui_kit import C, px

NIGHT = ui.DARK  # vẽ đè lên hình game nên luôn dùng màu tối
EDIT_ALPHA, PLAY_ALPHA = 0.66, 0.01
HINTS = {
    "open": "Đang mở chế độ chơi game…",
    "failed": "Chưa mở được kênh điều khiển. Kiểm tra cáp hoặc Wi-Fi rồi bật lại chế độ chơi game.",
    "denied": "Máy đang chặn điều khiển. Bật “Gỡ lỗi USB (Cài đặt bảo mật)” trong Tuỳ chọn nhà phát triển rồi "
              "khởi động lại máy.",
    "edit": "Kéo nút tới đúng chỗ trên hình. Bấm vào nút rồi bấm phím để đổi phím, bấm × để xoá.\n"
            "Lăn chuột trên cần WASD để chỉnh cỡ.\n"
            "Game có thể khoá tài khoản khi phát hiện phím chuột, nên thử bằng tài khoản phụ.",
    "wait": "Bấm phím muốn gán cho nút này. Muốn gán chuột thì bấm chuột ngay trên nút. Esc để thôi.",
    "reserved": "Phím này app đang dùng riêng (WASD, Ctrl, Alt, Esc, F7, F8, F10, phím - và =). Chọn phím khác.",
    "play": "F8 hoặc Esc: quay lại cài nút",
    "play_look": "F8 hoặc Esc: quay lại cài nút.   Ctrl: khoá chuột để xoay góc nhìn, bấm lần nữa để hiện con trỏ.\n"
                 "Phím - và =: giảm, tăng độ nhạy chuột. Bấm lúc đang ngắm thì chỉ đổi độ nhạy khi ngắm.",
    "zoom": "Đặt nút này đúng lên nút “Điều chỉnh” hiện ra khi bật ống ngắm 6x, 8x trong PUBG.\n"
            "Khi ngắm, lăn chuột lên là phóng to, lăn xuống là thu nhỏ.",
    "sens": "Độ nhạy chuột: {sens}",
    "aim": "Độ nhạy khi ngắm: {aim}",
    "car": "Nút dùng khi lái xe, thay cho nút cùng phím lúc đi bộ. Kéo về đúng chỗ, bấm × để xoá.\n"
           "Khi chơi bấm F7 để đổi. Muốn app tự đổi: ngồi trên xe, chọn nút “Xuống xe” rồi chụp mẫu.\n"
           "Game đặt lái bằng cần tròn thì xoá bốn nút W A S D ở đây.",
    "shot": "Đã chụp {shots} mẫu. Chụp thêm ở chỗ nền khác (sáng, tối) thì nhận đúng hơn.",
    "flat": "Chưa thấy biểu tượng nào ở đây. Vào game cho nút đó hiện ra, kéo nút này đè đúng lên rồi gạt lại công tắc.",
    "moved": "Nút vừa dời chỗ nên mẫu cũ đã bỏ. Khi biểu tượng đang hiện, gạt lại công tắc để chụp mẫu mới.",
    "ride": "Đang dùng nút lái xe. F7 để đổi lại.",
    "walk": "Đang dùng nút đi bộ.",
}


class Setup(tk.Toplevel):

    def __init__(self, game: "GameMode", parent):
        super().__init__(parent, bg="#000000")
        self.withdraw()
        self.overrideredirect(True)
        self.game, self.rect, self.picked, self.waiting, self.drag = game, None, None, False, None
        self.taken = None
        self.cv = cv = tk.Canvas(self, bg="#000000", highlightthickness=0, bd=0)
        cv.pack(fill="both", expand=True)
        cv.bind("<Button-1>", self._press)
        cv.bind("<B1-Motion>", self._motion)
        cv.bind("<ButtonRelease-1>", self._release)
        cv.bind("<Button-2>", lambda e: self._mouse_key(e, 4))
        cv.bind("<Button-3>", lambda e: self._mouse_key(e, gk.VK_RBUTTON))
        cv.bind("<MouseWheel>", self._wheel)
        cv.bind("<Key>", self._key)
        self.protocol("WM_DELETE_WINDOW", game.turn_off)
        self.update_idletasks()
        self.hwnd = win.root_hwnd(self.winfo_id())
        win.no_ime(cv.winfo_id())  # bộ gõ tiếng Việt của Windows không được giữ phím lại

    # ---- vẽ
    @property
    def r(self) -> int:
        """Bán kính một nút, to nhỏ theo hình game."""
        return max(px(14), round(max(self.rect.w, self.rect.h) * .022))

    def _font(self, size, weight="normal"):
        return ui.font(max(6, round(size * self.r / px(25))), weight)

    def draw(self):
        cv = self.cv
        cv.delete("all")
        if self.game.state != "edit" or not self.rect:
            return
        r = self.r
        for item in sorted(self.game.page(), key=lambda i: ("look", "move", "zoom", "tap").index(i["type"])):
            x, y = item["x"] * self.rect.w, item["y"] * self.rect.h
            on = item is self.picked
            edge = NIGHT["warn"] if on else NIGHT["accent"]
            if item["type"] == "look":
                w, h = gk.LOOK_RANGE[0] * self.rect.w, gk.LOOK_RANGE[1] * self.rect.h
                cv.create_rectangle(x - w, y - h, x + w, y + h, outline=edge, dash=(6, 5), width=px(2))
                self._disc(x, y, r, edge, f"Xoay\n{gk.sens_text(item['sens'])}")
            elif item["type"] == "move":
                far = item["r"] * self.rect.w
                cv.create_oval(x - far, y - far, x + far, y + far, outline=edge, width=px(2))
                for name, dx, dy in (("W", 0, -1), ("A", -1, 0), ("S", 0, 1), ("D", 1, 0)):
                    cv.create_text(x + dx * far * .72, y + dy * far * .72, text=name, fill="#FFFFFF",
                                   font=self._font(11, "bold"))
                cv.create_image(x, y, image=ui.disc(px(14), edge))
            elif item["type"] == "zoom":
                self._disc(x, y, r, edge, "Lăn chuột")
                cv.create_text(x, y + r * 1.36, text="Phóng to ống ngắm", fill="#FFFFFF", font=self._font(9))
            else:
                self._disc(x, y, r, edge, "?" if on and self.waiting or not item.get("vk") else gk.key_name(item["vk"]))
                name = item.get("name") or ""
                if gk.is_menu(item) and self.game._item("look"):
                    name = f"{name} (hiện chuột)".strip()
                if item.get("icon"):
                    name = f"{name} (nhận bằng hình)".strip()
                if name:
                    cv.create_text(x, y + r * 1.36, text=name, fill="#FFFFFF", font=self._font(9))
            if on and item["type"] != "zoom":
                bx, by = self._badge(item)
                cv.create_image(bx, by, image=ui.disc(round(r * .88), NIGHT["error"]))
                cv.create_text(bx, by, text=ui.ICON["close"], fill="#000000",
                               font=ui.icon_font(max(5, round(8 * r / px(25)))))

    def _disc(self, x, y, r, edge, text):
        self.cv.create_image(x, y, image=ui.disc(2 * r, edge))
        self.cv.create_image(x, y, image=ui.disc(2 * r - px(5), NIGHT["well"]))
        self.cv.create_text(x, y, text=text, fill="#FFFFFF", width=2 * r, justify="center",
                            font=self._font(11 if len(text) < 3 else 8, "bold"))

    def _badge(self, item):
        r = self.r
        return item["x"] * self.rect.w + r, item["y"] * self.rect.h - r

    # ---- chuột, phím khi cài nút
    def _hit(self, e):
        best = None
        for item in self.game.page():
            reach = item["r"] * self.rect.w if item["type"] == "move" else self.r
            far = ((e.x - item["x"] * self.rect.w) ** 2 + (e.y - item["y"] * self.rect.h) ** 2) ** .5
            if far <= reach and (not best or (item["type"] != "tap", far) < best[0]):
                best = ((item["type"] != "tap", far), item)
        return best and best[1]

    def _press(self, e):
        self.game.focus()
        if self.game.state != "edit":
            return
        if self.picked and self.picked["type"] != "zoom":
            bx, by = self._badge(self.picked)
            if (e.x - bx) ** 2 + (e.y - by) ** 2 <= (self.r * .52) ** 2:
                return self.game.remove(self.picked)
        item = self._hit(e)
        if item and item is self.picked and self.waiting:
            return self.assign(gk.VK_LBUTTON)
        self.select(item)
        if item:
            self.drag = [item, e.x - item["x"] * self.rect.w, e.y - item["y"] * self.rect.h, e.x, e.y, False]

    def _motion(self, e):
        if not self.drag:
            return
        item, ox, oy, sx, sy, moved = self.drag
        if moved or abs(e.x - sx) + abs(e.y - sy) > px(4):
            self.drag[5] = True
            item["x"] = round(max(0.0, min(1.0, (e.x - ox) / self.rect.w)), 4)
            item["y"] = round(max(0.0, min(1.0, (e.y - oy) / self.rect.h)), 4)
            if item["type"] == "look":
                gk.tidy_look(item)
            self.draw()

    def _release(self, e):
        if not self.drag:
            return
        item, moved = self.drag[0], self.drag[5]
        self.drag = None
        if moved:
            self.game.changed()
            if item.pop("icon", None):
                self.game.unshare(item)
                self.game.save()
                self.draw()
                self.game.say("moved")
        elif item["type"] == "tap":
            self.select(item, True)

    def _mouse_key(self, e, vk):
        if self.waiting and self._hit(e) is self.picked:
            self.assign(vk)

    def _wheel(self, e):
        player = self.game.player
        if player:
            return player.wheel.append(e.delta / 120)
        item = self._hit(e) if self.game.state == "edit" else None
        step = 1 if e.delta > 0 else -1
        if item and item["type"] == "move":
            item["r"] = round(max(.03, min(.2, item["r"] + step * .005)), 4)
        elif item and item["type"] == "look":
            item["sens"] = gk.step_sens(item["sens"], step)
        else:
            return
        self.game.changed()
        self.draw()

    def _key(self, e):
        if self.game.state == "edit":
            if self.waiting:
                if e.keycode == 27:
                    self.select(None)
                else:
                    self.assign(e.keycode)
            elif e.keycode == 46 and self.picked:
                self.game.remove(self.picked)
        return "break"  # Tab không được nhảy sang widget khác

    def select(self, item, waiting=False):
        self.picked, self.waiting = item, waiting
        self.game.say("wait" if waiting else "zoom" if item and item["type"] == "zoom" else "edit")
        self.draw()

    def assign(self, vk):
        if not gk.allowed(vk, self.picked) or vk not in gk.VK_NAMES and gk.key_name(vk).startswith("Phím"):
            return self.game.say("reserved")
        self.taken = None
        for other in self.game.page():
            if other is not self.picked and other.get("vk") == vk and not other.get("icon") and not self.picked.get("icon"):
                other["vk"] = 0  # mỗi phím chỉ thuộc một nút, trừ nút nhận bằng hình
                self.taken = self.picked, other, vk  # nếu sau đó nút này được chụp mẫu thì trả phím lại để dùng chung
        self.picked["vk"] = vk
        self.game.changed()
        self.select(None)


class Marks(tk.Toplevel):
    KEY = "#010101"  # màu này thành trong suốt

    def __init__(self, game: "GameMode", parent):
        super().__init__(parent, bg=self.KEY)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-transparentcolor", self.KEY, "-alpha", .7)
        self.game = game
        self.cv = tk.Canvas(self, bg=self.KEY, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.update_idletasks()
        self.hwnd = win.root_hwnd(self.winfo_id())

    def draw(self):
        cv, player, rect = self.cv, self.game.player, self.game.setup.rect
        cv.delete("all")
        if not player:
            return
        self.geometry(f"{rect.w}x{rect.h}+{rect.x}+{rect.y}")
        off = self.game.setup.r * 1.3
        # chỗ chữ không được đè: ô app soi để nhận biểu tượng, và chữ đã đặt trước
        self.busy = [(x, y, x + w, y + h) for x, y, w, h in
                     (gk.icon_box(i, win.Rect(0, 0, rect.w, rect.h)) for i in player.taps if i.get("icon"))]
        for vk, group in player.keys.items():
            for finger in group:
                item = player.taps[finger - player.FIRST_TAP]
                x, y = item["x"] * rect.w, item["y"] * rect.h
                self._label([(x, y + off), (x, y - off)], gk.key_name(vk))
        if player.move_on:
            far = player.move["r"] * rect.w
            for name, dx, dy in (("W", 0, -1), ("A", -1, 0), ("S", 0, 1), ("D", 1, 0)):
                self._label([(player.move["x"] * rect.w + dx * far, player.move["y"] * rect.h + dy * far)], name)

    def _label(self, spots, text):
        """Ghi chữ ở chỗ trống đầu tiên trong spots; không chỗ nào trống thì lấy chỗ đầu."""
        cv, rect = self.cv, self.game.setup.rect
        t = cv.create_text(0, 0, text=text, fill="#FFFFFF", font=self.game.setup._font(8, "bold"))
        x0, y0, x1, y1 = cv.bbox(t)
        w, h = (x1 - x0) / 2 + px(4), (y1 - y0) / 2 + px(1)
        boxes = []
        for x, y in spots:
            x = min(max(x, w + 1), rect.w - w - 1)  # nút sát mép: đẩy chữ vào trong
            boxes.append((x - w, y - h, x + w, y + h))
        free = [b for b in boxes if b[1] > 0 and b[3] < rect.h and
                not any(b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3] for o in self.busy)]
        box = (free or boxes)[0]
        self.busy.append(box)
        cv.coords(t, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        cv.tag_lower(cv.create_rectangle(*box, fill=NIGHT["well"], outline=NIGHT["accent"]), t)


class SensRow(tk.Frame):
    """Một dòng độ nhạy: thanh trượt, nút − / + và ô gõ số. kind: "sens" hoặc "aim" (lúc ngắm)."""

    def __init__(self, panel, box, title, kind):
        super().__init__(box, bg=C["card"])
        self.panel, self.game, self.kind, self.shown = panel, panel.game, kind, ""
        tk.Label(self, text=title, bg=C["card"], fg=C["ink"], font=ui.font(10), width=17, anchor="w").pack(side="left")
        self.slider = ui.Slider(self, px(270), lambda v: self.game.set_sens(max(gk.SENS_MIN, 2 * v), kind), wheel=True,
                                focusable=False)
        self.slider.pack(side="left", padx=px(8))
        add = lambda step: lambda *e: panel._run(lambda: self.game.add_sens(step, kind))
        panel._button("−", lambda: self.game.add_sens(-1, kind), parent=self, width=px(36))
        edge = tk.Frame(self, bg=C["line"], padx=1, pady=1)
        edge.pack(side="left", padx=(0, px(8)))
        digits = self.register(lambda s: bool(re.fullmatch(r"[0-9]{0,3}([.,][0-9]?)?", s)))
        self.number = n = tk.Entry(edge, bg=C["well"], fg=C["ink"], insertbackground=C["ink"], relief="flat", width=4,
                                   justify="center", font=ui.font(11, "bold"), bd=px(5), validate="key",
                                   validatecommand=(digits, "%P"))
        n.pack()
        panel._button("+", lambda: self.game.add_sens(1, kind), parent=self, width=px(36))
        n.bind("<Button-1>", self._type)
        n.bind("<FocusIn>", lambda e: (edge.configure(bg=C["accent"]), n.after_idle(n.select_range, 0, "end")))
        n.bind("<FocusOut>", lambda e: (edge.configure(bg=C["line"]), panel.commit()))
        n.bind("<Return>", lambda e: self.game.focus())
        n.bind("<Escape>", lambda e: (n.delete(0, "end"), self.game.focus()))  # ô trống: trả về số cũ
        n.bind("<Up>", add(1))
        n.bind("<Down>", add(-1))

    def _type(self, _):
        """Hộp lệnh không tự nhận bàn phím, bấm vào ô số thì phải lấy."""
        if win.foreground_window() != self.panel.hwnd:
            win.user32.SetForegroundWindow(self.panel.hwnd)
            self.number.focus_force()

    def show(self, sens):
        self.slider.set(min(100, round(sens / 2)))
        self.shown = gk.sens_text(sens)
        if self.number.get() != self.shown:
            self.number.delete(0, "end")
            self.number.insert(0, self.shown)


class Panel(tk.Toplevel):
    def __init__(self, game: "GameMode", parent):
        super().__init__(parent, bg=C["card"])
        self.withdraw()
        self.overrideredirect(True)
        self.game = game
        box = tk.Frame(self, bg=C["card"], padx=px(12), pady=px(10))
        box.pack()
        self.row = tk.Frame(box, bg=C["card"])
        self.play = self._button("Chơi (F8)", game.play, "primary")
        self._button("Thêm nút", game.add_tap)
        self.move = self._button("Thêm cần WASD", lambda: game.toggle_item("move"))
        self.look = self._button("Thêm xoay bằng chuột", lambda: game.toggle_item("look"))
        self._button("Tắt", game.turn_off)
        self.sens, self.aim = SensRow(self, box, "Độ nhạy chuột", "sens"), SensRow(self, box, "Độ nhạy khi ngắm", "aim")
        self.slider, self.number = self.sens.slider, self.sens.number
        self.menu = ui.Toggle(box, "Bấm nút này thì tự hiện chuột, bấm lại thì khoá chuột", game.set_menu, px(440),
                              focusable=False)
        self.icon = tk.Frame(box, bg=C["card"])
        self.icon_on = ui.Toggle(self.icon, "Nút lúc hiện lúc không (mở cửa, lên xe): chụp mẫu để nhận ra", game.set_icon,
                                 px(470), focusable=False)
        self.icon_on.pack(side="left")
        self.more = self._button("Chụp thêm mẫu", lambda: game.set_icon(True), parent=self.icon)
        self.eye = ui.Toggle(box, "Giữ phím này rồi rê chuột để nhìn quanh (nút con mắt)", game.set_eye, px(440),
                             focusable=False)
        self.opts = tk.Frame(box, bg=C["card"])
        self.car = self._button("Nút lái xe", game.flip_page, parent=self.opts)
        self.marks = ui.Toggle(self.opts, "Hiện phím trên hình khi chơi", game.set_marks, px(260), focusable=False)
        self.marks.pack(side="left", padx=px(8))
        self.text = tk.Label(box, bg=C["card"], fg=C["ink"], font=ui.font(10), justify="left", wraplength=px(600))
        self.text.pack(side="bottom", anchor="w")
        self.update_idletasks()
        self.hwnd = win.root_hwnd(self.winfo_id())
        win.make_tool_window(self.hwnd)

    def _button(self, text, command, kind="plain", parent=None, width=None):
        b = ui.Button(parent or self.row, text, lambda: self._run(command), kind, width, focusable=False)
        b.pack(side="left", padx=(0, px(8)))
        return b

    def _run(self, command):
        self.commit()  # số vừa gõ phải được nhận trước khi nút khác chạy
        command()

    def commit(self):
        """Nhận số đang gõ trong hai ô độ nhạy. Ô trống thì trả về số cũ."""
        typed = [(row.kind, row.number.get()) for row in (self.sens, self.aim) if row.number.get() != row.shown]
        for kind, text in typed:
            if not self.game.closed:
                self.game.set_sens(float("0" + text.replace(",", ".")), kind)

    def show(self, text, buttons, look=None, item=None):
        """look: nút xoay, None nếu không dùng. item: nút đang chọn, để hiện các công tắc riêng của nó."""
        self.text.configure(text=text)
        item = item or {}
        locks = buttons and bool(item) and bool(look)  # không có xoay bằng chuột thì không có khoá chuột
        icon = bool(item.get("icon"))
        for part, on in ((self.row, buttons), (self.sens, buttons and bool(look) and not item),
                         (self.aim, buttons and bool(look) and not item),
                         (self.opts, buttons and not item), (self.menu, locks), (self.icon, buttons and bool(item)),
                         (self.eye, locks)):
            if on:
                part.pack(side="top", anchor="w", pady=(0, px(8)))
            else:
                part.pack_forget()
        self.menu.set(bool(item) and gk.is_menu(item))
        self.icon_on.set(icon)
        self.eye.set(bool(item.get("eye")))
        self.marks.set(self.game.dev.cfg["marks"])
        self.more.pack_forget()
        if icon:
            self.more.pack(side="left")
        if look:
            self.show_sens(look)
        self.update_idletasks()

    def show_sens(self, look):
        for row in (self.sens, self.aim):
            row.show(look.get(row.kind, look["sens"]))


class GameMode:
    """Một lần bật chế độ chơi game cho một thiết bị đang chiếu. Mọi hàm chạy ở luồng giao diện, trừ _load."""

    def __init__(self, engine, dev, parent, on_off):
        self.engine, self.dev, self.on_off = engine, dev, on_off
        self.state = "open"  # open -> edit <-> play; failed
        self.package, self.size, self.layout = "", None, []
        self.player = self.hwnd = None
        self.car = False      # màn cài nút đang mở trang nút lái xe
        self.riding = False   # lúc chơi đang dùng nút lái xe
        self.free = True      # lần chơi đầu bắt đầu bằng con trỏ để bấm được sảnh game
        self.f8 = self.closed = False
        self.found = None     # kết quả mới từ luồng nền
        self.loading = threading.Event()
        self.shape = self.checked = None  # cỡ cửa sổ chiếu bây giờ, và lúc hỏi máy lần gần nhất
        self.asked, self.full = 0.0, False
        self.hide_hint = None
        self.link = gk.TouchLink(engine.tools, engine.adb, dev.link, lambda s: engine._log(f"game-{dev.key}", s))
        self.setup, self.marks, self.panel = Setup(self, parent), Marks(self, parent), Panel(self, parent)
        self.say("open")
        self._load_async(True)

    # ---- luồng nền: hỏi máy đang mở ứng dụng nào, mở kênh chạm
    def _load_async(self, first=False, quiet=False):
        """quiet: chỉ xem máy có xoay không, không đổi bố cục theo ứng dụng và bỏ qua lỗi."""
        self.full |= not quiet
        if not self.loading.is_set():
            self.loading.set()
            quiet, self.full, self.asked = not self.full, False, time.monotonic()
            threading.Thread(target=self._load, args=(first, quiet, self.shape), daemon=True).start()

    def _load(self, first, quiet, shape):
        try:
            ok = self.link.open() if first else True
            self.found = (quiet, shape, ok, *gk.parse_focus(self.engine.adb.shell(self.link.serial, gk.FOCUS)))
        except Exception as e:  # luồng nền hỏng thì giao diện vẫn phải báo được
            self.engine._log(f"game-{self.dev.key}", repr(e))
            self.found = (quiet, shape, False, "", None)
        finally:
            self.loading.clear()
            if self.closed:
                self.link.close()

    def _apply(self, quiet, shape, ok, package, size):
        if size:
            self.checked = shape
        if quiet:
            self.size = size or self.size
            return
        if not ok or not (size or self.size):
            self.state = "failed"
            return self.say("failed")
        self.size = size or self.size
        if package and package != self.package or self.state == "open":
            self._stop_player()
            self.package = package or self.package
            saved = self.dev.cfg["games"].get(self.package)
            self.layout = copy.deepcopy(saved) if saved is not None else gk.default_layout(self.package)
            look = self._item("look")
            if look:
                gk.tidy_look(look)
            if look and saved is not None:
                self.dev.cfg["sens"] = look["sens"]
            elif look:
                look["sens"] = self.dev.cfg["sens"]
            if "pubg" in self.package and not self._item("zoom"):
                self.layout.append(dict(gk.ZOOM))  # bố cục lưu từ bản cũ
                if not any(i.get("vk") == gk.EYE["vk"] for i in self.layout):
                    self.layout.append(dict(gk.EYE))
            self.car = self.riding = False
            for item in self.layout:
                if item.get("vk") and not gk.allowed(item["vk"], item):
                    item["vk"] = 0  # bố cục lưu từ bản cũ có thể dùng phím mà app vừa giữ riêng
            self.edit()

    # ---- lệnh
    def edit(self):
        self._stop_player()
        self.state = "edit"
        self.setup.attributes("-alpha", EDIT_ALPHA)
        self.setup.cv.configure(cursor="arrow")
        self.setup.select(None)
        self.focus()

    def play(self):
        rect = self.setup.rect
        if self.state != "edit" or not rect:
            return
        self.panel.commit()
        if not self.link.alive:
            self.state = "failed"
            return self.say("failed")
        if self.link.denied:
            return self.say("denied")
        if (self.shape[0] > self.shape[1]) != (self.size[0] > self.size[1]) and self.shape != self.checked:
            return self._load_async()  # máy vừa xoay, chờ kích thước mới
        self.setup.picked, self.setup.waiting = None, False
        self.state = "play"
        self.setup.draw()
        self.setup.attributes("-alpha", PLAY_ALPHA)
        self.focus()
        self.player = p = gk.Player(self.link, self.layout, self.size, rect, self.setup.hwnd)
        p.free = self.free or not p.look
        p.car = self.riding and any(i.get("car") for i in p.taps)
        p._set_keys()
        p.start()
        self.sens = p.look and (p.look["sens"], p.look.get("aim"))
        self.marks.draw()
        self.say("play_look" if p.look else "play")
        self.hide_hint = self.setup.after(5000, self._hide_hint)
        self._load_async()  # nếu máy đã chuyển sang ứng dụng khác thì lấy bố cục của ứng dụng đó

    def turn_off(self):
        self.on_off()

    def add_tap(self):
        if self.state == "edit":
            item = {"type": "tap", "vk": 0, "x": .5, "y": .5, "name": "", **({"car": True} if self.car else {})}
            self.layout.append(item)
            self.focus()
            self.changed()
            self.setup.select(item, True)

    def toggle_item(self, kind):
        if self.state != "edit":
            return
        self.car = False
        old = self._item(kind)
        if old:
            self.layout.remove(old)
        else:
            self.layout.append({"type": "move", "x": .16, "y": .72, "r": .07} if kind == "move" else
                               {"type": "look", "x": .62, "y": .38, "sens": self.dev.cfg["sens"]})
        self.changed()
        self.setup.select(None)

    def remove(self, item):
        if item["type"] == "zoom":  # không lăn chuột thì nút này không làm gì, nên không cần xoá
            return
        self.layout.remove(item)
        self.setup.picked = None
        self.changed()
        self.setup.select(None)

    def save(self):
        self.dev.cfg["games"][self.package] = copy.deepcopy(self.layout)
        look = self._item("look")
        if look:
            self.dev.cfg["sens"] = look["sens"]
        self.engine.store.dirty = True  # luồng quét ghi ra đĩa

    def changed(self):
        self.save()
        self.say("edit")

    def set_sens(self, sens, kind="sens"):
        """Thanh trượt hoặc ô số ở màn cài nút. 0: giữ số cũ. kind="aim": số dùng khi đang ngắm."""
        look = self._item("look")
        if look and self.state == "edit":
            old = look.get(kind, look["sens"])
            sens = gk.tidy_sens(sens) if sens else old
            if sens != old:
                look[kind] = sens
                self.save()
                self.setup.draw()
            self.panel.show_sens(look)

    def page(self) -> list:
        """Các nút của trang đang cài: đi bộ hoặc lái xe."""
        return [i for i in self.layout if bool(i.get("car")) == self.car]

    def flip_page(self):
        if self.state == "edit":
            self.car = not self.car
            if self.car and not self.page():
                self.layout += gk.car_layout()
                self.save()
            self.setup.select(None)

    def set_marks(self, on):
        self.dev.cfg["marks"] = on
        self.engine.store.dirty = True
        self.panel.marks.set(on)

    def set_eye(self, on):
        item = self.setup.picked
        if self.state == "edit" and item:
            item.pop("eye", None)
            if on:
                item["eye"] = True
            self.save()
            self.say(self.hint)

    def set_icon(self, on):
        """Chụp mẫu biểu tượng ngay dưới nút đang chọn, hoặc bỏ mẫu."""
        item = self.setup.picked
        if self.state != "edit" or not item:
            return
        if on:
            client = win.client_rect(self.hwnd)
            x, y, w, h = gk.icon_box(item, self.setup.rect)
            size = gk.ICON_N, gk.ICON_N
            shot = gk.icon_feature(win.grab(x - client.x, y - client.y, w, h, size, self.hwnd))  # lớp phủ không lọt vào
            if gk.icon_strength(shot) < gk.ICON_MIN:
                return self.say("flat")
            gk.add_shot(item, shot)
            mine, other, vk = self.setup.taken or (None, None, 0)
            if mine is item and item["vk"] == vk and not other["vk"]:
                other["vk"] = vk  # hai nút cùng phím, lúc chơi chọn theo hình
            self.setup.taken = None
        else:
            item.pop("icon", None)
            self.unshare(item)
        self.save()
        self.setup.waiting = self.setup.waiting or not item["vk"]
        self.say("shot" if on else "wait" if self.setup.waiting else "edit")
        self.setup.draw()

    def unshare(self, item):
        """Nút không còn mẫu thì không được chung phím với nút khác."""
        if any(i is not item and i.get("vk") == item["vk"] and not i.get("icon") for i in self.page()):
            item["vk"] = 0

    def set_menu(self, on):
        """Bật/tắt tự hiện chuột cho nút đang chọn."""
        if self.state == "edit" and self.setup.picked:
            self.setup.picked["menu"] = on
            self.save()
            self.say(self.hint)
            self.setup.draw()

    def add_sens(self, step, kind="sens"):
        look = self._item("look")
        if look:
            old = look.get(kind, look["sens"])
            self.set_sens(gk.tidy_sens(old + (step if old + step >= 10 else step / 2)), kind)

    def _keep_sens(self) -> bool:
        """Người chơi vừa bấm phím chỉnh độ nhạy: lưu lại. Trả về True nếu có đổi."""
        look = self.player.look
        if not look or (look["sens"], look.get("aim")) == self.sens:
            return False
        self.sens = look["sens"], look.get("aim")
        self.save()
        return True

    def focus(self):
        self.panel.commit()
        if self.dev.hwnd:
            win.raise_window(self.dev.hwnd)
        win.user32.SetForegroundWindow(self.setup.hwnd)
        self.setup.cv.focus_force()

    def say(self, hint):
        if self.hide_hint:
            self.setup.after_cancel(self.hide_hint)
            self.hide_hint = None
        self.hint = hint
        p = self.panel
        p.move.configure_text("Bỏ cần WASD" if self._item("move") else "Thêm cần WASD")
        p.look.configure_text("Bỏ xoay bằng chuột" if self._item("look") else "Thêm xoay bằng chuột")
        look = self._item("look")
        picked = self.setup.picked
        if hint == "edit" and self.car:
            hint = "car"
        text = HINTS[hint].format(sens=look and gk.sens_text(look["sens"]),
                                  aim=look and gk.sens_text(look.get("aim", look["sens"])), shots=picked and picked.get("shots"))
        p.car.configure_text("Nút đi bộ" if self.car else "Nút lái xe")
        menus = [gk.key_name(i["vk"]) for i in self.layout if i["type"] == "tap" and i.get("vk") and gk.is_menu(i)]
        if hint == "play_look" and menus:
            text += f"\nPhím {', '.join(menus)}: mở ra thì chuột tự hiện, bấm lại thì khoá chuột."
        if hint == "play_look" and self._item("zoom"):
            text += "\nLăn chuột: phóng to, thu nhỏ ống ngắm. Khi hiện con trỏ thì phóng to, thu nhỏ bản đồ."
        if hint == "play_look" and any(i.get("car") for i in self.layout):
            text += "\nF7: đổi giữa nút đi bộ và nút lái xe."
        p.show(text, self.state == "edit", look, picked if picked and picked["type"] == "tap" else None)

    def _hide_hint(self):
        self.hide_hint, self.hint = None, None
        self.panel.withdraw()

    def _item(self, kind):
        return next((i for i in self.layout if i["type"] == kind), None)

    def _stop_player(self):
        if self.player:
            self.free = self.player.free
            self.player.stop.set()
            self.player.thread.join(1)
            self._keep_sens()
            self.player = None
            self.f8 = True  # phím F8 có thể còn đang giữ, chờ thả ra đã

    # ---- gọi liên tục từ ControlBar.follow
    def follow(self, hwnd) -> int:
        """Đặt lớp phủ đúng lên hình. Trả về cửa sổ trên cùng để thanh điều khiển nằm trên nó."""
        if self.found:
            found, self.found = self.found, None
            self._apply(*found)
        self.hwnd = hwnd
        client = win.client_rect(hwnd)
        self.shape = client[2:]
        rect = gk.fit(client, self.size)
        if rect != self.setup.rect:
            old, self.setup.rect = self.setup.rect, rect
            if not old or old[2:] != rect[2:]:
                self.setup.geometry(f"{rect.w}x{rect.h}+{rect.x}+{rect.y}")
                if self.player:
                    self.edit()
                self.setup.draw()
            elif self.player:
                self.player.rect = rect
                self.marks.draw()
        if self.size and (rect != client or self.shape == win.monitor_rects(hwnd)[0][2:]):
            # Cửa sổ khác tỉ lệ với máy: hoặc máy vừa xoay, hoặc đang toàn màn hình. Khi toàn màn hình, máy xoay
            # thì cửa sổ vẫn y nguyên nên phải hỏi máy đều đặn.
            new = self.shape != self.checked
            if time.monotonic() - self.asked > (.3 if new else 2):
                self._load_async(quiet=bool(self.player) or not new)
        if self.full:
            self._load_async()  # lần hỏi trước còn đang chạy nên chưa hỏi được
        if self.player and self.player.stop.is_set():
            lost = not self.link.alive
            self.edit() if win.foreground_window() == self.setup.hwnd else self._edit_quietly()
            if lost:
                self.state = "failed"
                self.say("failed")
        elif self.player:
            cursor = "arrow" if self.player.free else "none"
            if self.setup.cv["cursor"] != cursor:
                self.setup.cv.configure(cursor=cursor)
            if self.player.car != self.riding:
                self.riding = self.player.car
                self.marks.draw()
                self.say("ride" if self.riding else "walk")
                self.hide_hint = self.setup.after(1500, self._hide_hint)
            if self._keep_sens():
                self.say("aim" if self.player.aiming else "sens")
                self.hide_hint = self.setup.after(1500, self._hide_hint)
        down = bool(win.user32.GetAsyncKeyState(gk.VK_F8) & 0x8000)
        if down and not self.f8 and self.state == "edit" and win.foreground_window() in (self.setup.hwnd, self.panel.hwnd, hwnd):
            self.play()
        self.f8 = down
        if self.link.denied and self.state == "play":
            self.edit()
            self.say("denied")

        top = hwnd
        if self.state in ("edit", "play"):
            if not self.setup.winfo_viewable():
                self.setup.deiconify()
            win.place_above(self.setup.hwnd, hwnd, rect.x, rect.y)
            top = self.setup.hwnd
        else:
            self.setup.withdraw()
        if self.state == "play" and self.dev.cfg["marks"]:
            if not self.marks.winfo_viewable():
                self.marks.deiconify()
                win.click_through(self.marks.hwnd)
            win.place_above(self.marks.hwnd, top, rect.x, rect.y)
            top = self.marks.hwnd
        else:
            self.marks.withdraw()
        if self.hint:
            work = win.monitor_rects(hwnd)[1]
            w = self.panel.winfo_reqwidth()
            x = max(work.x, min(rect.x + (rect.w - w) // 2, work.right - w))
            if not self.panel.winfo_viewable():
                self.panel.deiconify()
                win.make_tool_window(self.panel.hwnd)
            win.place_above(self.panel.hwnd, top, x, rect.y + px(8))
            top = self.panel.hwnd
        return top

    def _edit_quietly(self):
        """Người dùng đã chuyển sang cửa sổ khác: dừng chơi nhưng không giành lại tiêu điểm."""
        focus, self.focus = self.focus, lambda: None
        try:
            self.edit()
        finally:
            self.focus = focus

    def hide(self):
        """Cửa sổ chiếu bị thu nhỏ."""
        if self.player:
            self._edit_quietly()
        self.setup.withdraw()
        self.marks.withdraw()
        self.panel.withdraw()

    def close(self):
        self._stop_player()
        self.closed = True
        if self.hide_hint:
            self.setup.after_cancel(self.hide_hint)
        self.setup.destroy()
        self.marks.destroy()
        self.panel.destroy()
        if not self.loading.is_set():
            threading.Thread(target=self.link.close, daemon=True).start()
