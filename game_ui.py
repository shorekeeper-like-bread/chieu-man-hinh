"""
game_ui.py - Nút "Chơi game" trên thanh điều khiển: bật thì hiện màn cài nút, bấm Chơi thì phím và chuột thành cú chạm.

  Setup     lớp phủ mờ trên cửa sổ chiếu để kéo nút, gán phím; khi chơi nó gần như trong suốt và nhận phím/chuột
  Panel     hộp lệnh nhỏ ở mép trên cửa sổ chiếu
  GameMode  nối hai thứ trên với game_keys; mỗi ứng dụng trên mỗi máy nhớ một bố cục riêng

Tắt chế độ này thì không có gì của nó chạy trên máy hay trên laptop.
"""
from __future__ import annotations

import copy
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
    "reserved": "Phím này app đang dùng riêng (WASD, Ctrl, Alt, Esc, F8, F10, phím - và =). Chọn phím khác.",
    "play": "F8 hoặc Esc: quay lại cài nút",
    "play_look": "F8 hoặc Esc: quay lại cài nút.   Ctrl: khoá chuột để xoay góc nhìn, bấm lần nữa để hiện con trỏ.\n"
                 "Phím - và =: giảm, tăng độ nhạy chuột.",
    "sens": "Độ nhạy chuột: {sens}",
}


class Setup(tk.Toplevel):

    def __init__(self, game: "GameMode", parent):
        super().__init__(parent, bg="#000000")
        self.withdraw()
        self.overrideredirect(True)
        self.game, self.rect, self.picked, self.waiting, self.drag = game, None, None, False, None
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
        for item in sorted(self.game.layout, key=lambda i: ("look", "move", "tap").index(i["type"])):
            x, y = item["x"] * self.rect.w, item["y"] * self.rect.h
            on = item is self.picked
            edge = NIGHT["warn"] if on else NIGHT["accent"]
            if item["type"] == "look":
                w, h = gk.LOOK_RANGE[0] * self.rect.w, gk.LOOK_RANGE[1] * self.rect.h
                cv.create_rectangle(x - w, y - h, x + w, y + h, outline=edge, dash=(6, 5), width=px(2))
                self._disc(x, y, r, edge, f"Xoay\n{item['sens']}")
            elif item["type"] == "move":
                far = item["r"] * self.rect.w
                cv.create_oval(x - far, y - far, x + far, y + far, outline=edge, width=px(2))
                for name, dx, dy in (("W", 0, -1), ("A", -1, 0), ("S", 0, 1), ("D", 1, 0)):
                    cv.create_text(x + dx * far * .72, y + dy * far * .72, text=name, fill="#FFFFFF",
                                   font=self._font(11, "bold"))
                cv.create_image(x, y, image=ui.disc(px(14), edge))
            else:
                self._disc(x, y, r, edge, "?" if on and self.waiting or not item.get("vk") else gk.key_name(item["vk"]))
                name = item.get("name") or ""
                if gk.is_menu(item) and self.game._item("look"):
                    name = f"{name} (hiện chuột)".strip()
                if name:
                    cv.create_text(x, y + r * 1.36, text=name, fill="#FFFFFF", font=self._font(9))
            if on:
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
        for item in self.game.layout:
            reach = item["r"] * self.rect.w if item["type"] == "move" else self.r
            far = ((e.x - item["x"] * self.rect.w) ** 2 + (e.y - item["y"] * self.rect.h) ** 2) ** .5
            if far <= reach and (not best or (item["type"] != "tap", far) < best[0]):
                best = ((item["type"] != "tap", far), item)
        return best and best[1]

    def _press(self, e):
        self.game.focus()
        if self.game.state != "edit":
            return
        if self.picked:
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
            self.draw()

    def _release(self, e):
        if not self.drag:
            return
        item, moved = self.drag[0], self.drag[5]
        self.drag = None
        if moved:
            self.game.changed()
        elif item["type"] == "tap":
            self.select(item, True)

    def _mouse_key(self, e, vk):
        if self.waiting and self._hit(e) is self.picked:
            self.assign(vk)

    def _wheel(self, e):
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
        self.game.say("wait" if waiting else "edit")
        self.draw()

    def assign(self, vk):
        if vk in gk.RESERVED or vk not in gk.VK_NAMES and gk.key_name(vk).startswith("Phím"):
            return self.game.say("reserved")
        for other in self.game.layout:
            if other is not self.picked and other.get("vk") == vk:
                other["vk"] = 0  # mỗi phím chỉ thuộc một nút
        self.picked["vk"] = vk
        self.game.changed()
        self.select(None)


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
        self.sens = tk.Frame(box, bg=C["card"])
        tk.Label(self.sens, text="Độ nhạy chuột", bg=C["card"], fg=C["ink"], font=ui.font(10)).pack(side="left")
        self.slider = ui.Slider(self.sens, px(300), lambda v: game.set_sens(max(gk.SENS_MIN, 2 * v)), wheel=True, focusable=False)
        self.slider.pack(side="left", padx=px(8))
        self._button("−", lambda: game.add_sens(-1), parent=self.sens, width=px(36))
        edge = tk.Frame(self.sens, bg=C["line"], padx=1, pady=1)
        edge.pack(side="left", padx=(0, px(8)))
        digits = self.register(lambda s: s == "" or s.isascii() and s.isdigit() and len(s) <= 3)
        self.number = n = tk.Entry(edge, bg=C["well"], fg=C["ink"], insertbackground=C["ink"], relief="flat", width=4,
                                   justify="center", font=ui.font(11, "bold"), bd=px(5), validate="key",
                                   validatecommand=(digits, "%P"))
        n.pack()
        self._button("+", lambda: game.add_sens(1), parent=self.sens, width=px(36))
        n.bind("<Button-1>", self._type)
        n.bind("<FocusIn>", lambda e: (edge.configure(bg=C["accent"]), n.after_idle(n.select_range, 0, "end")))
        n.bind("<FocusOut>", lambda e: (edge.configure(bg=C["line"]), self.commit()))
        n.bind("<Return>", lambda e: game.focus())
        n.bind("<Escape>", lambda e: (n.delete(0, "end"), game.focus()))  # ô trống: trả về số cũ
        n.bind("<Up>", lambda e: self._run(lambda: game.add_sens(1)))
        n.bind("<Down>", lambda e: self._run(lambda: game.add_sens(-1)))
        self.menu = ui.Toggle(box, "Bấm nút này thì tự hiện chuột, bấm lại thì khoá chuột", game.set_menu, px(440),
                              focusable=False)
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

    def _type(self, _):
        """Hộp lệnh không tự nhận bàn phím, bấm vào ô số thì phải lấy."""
        if win.foreground_window() != self.hwnd:
            win.user32.SetForegroundWindow(self.hwnd)
            self.number.focus_force()

    def commit(self):
        """Nhận số đang gõ trong ô độ nhạy. Ô trống thì trả về số cũ."""
        if not self.game.closed:
            self.game.set_sens(int(self.number.get() or 0))

    def show(self, text, buttons, sens=None, menu=None):
        self.text.configure(text=text)
        for part, on in ((self.row, buttons), (self.sens, buttons and sens is not None),
                         (self.menu, buttons and menu is not None)):
            if on:
                part.pack(side="top", anchor="w", pady=(0, px(8)))
            else:
                part.pack_forget()
        self.menu.set(bool(menu))
        if sens is not None:
            self.show_sens(sens)
        self.update_idletasks()

    def show_sens(self, sens):
        self.slider.set(min(100, round(sens / 2)))
        if self.number.get() != str(sens):
            self.number.delete(0, "end")
            self.number.insert(0, sens)


class GameMode:
    """Một lần bật chế độ chơi game cho một thiết bị đang chiếu. Mọi hàm chạy ở luồng giao diện, trừ _load."""

    def __init__(self, engine, dev, parent, on_off):
        self.engine, self.dev, self.on_off = engine, dev, on_off
        self.state = "open"  # open -> edit <-> play; failed
        self.package, self.size, self.layout = "", None, []
        self.player = None
        self.free = True      # lần chơi đầu bắt đầu bằng con trỏ để bấm được sảnh game
        self.f8 = self.closed = False
        self.found = None     # kết quả mới từ luồng nền
        self.loading = threading.Event()
        self.shape = self.checked = None  # cỡ cửa sổ chiếu bây giờ, và lúc hỏi máy lần gần nhất
        self.asked, self.full = 0.0, False
        self.hide_hint = None
        self.link = gk.TouchLink(engine.tools, engine.adb, dev.link, lambda s: engine._log(f"game-{dev.key}", s))
        self.setup, self.panel = Setup(self, parent), Panel(self, parent)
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
            if look and saved is not None:
                self.dev.cfg["sens"] = look["sens"]
            elif look:
                look["sens"] = self.dev.cfg["sens"]
            for item in self.layout:
                if item.get("vk") in gk.RESERVED:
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
        p.start()
        self.sens = p.look and p.look["sens"]
        self.say("play_look" if p.look else "play")
        self.hide_hint = self.setup.after(5000, self._hide_hint)
        self._load_async()  # nếu máy đã chuyển sang ứng dụng khác thì lấy bố cục của ứng dụng đó

    def turn_off(self):
        self.on_off()

    def add_tap(self):
        if self.state == "edit":
            item = {"type": "tap", "vk": 0, "x": .5, "y": .5, "name": ""}
            self.layout.append(item)
            self.focus()
            self.changed()
            self.setup.select(item, True)

    def toggle_item(self, kind):
        if self.state != "edit":
            return
        old = self._item(kind)
        if old:
            self.layout.remove(old)
        else:
            self.layout.append({"type": "move", "x": .16, "y": .72, "r": .07} if kind == "move" else
                               {"type": "look", "x": .62, "y": .38, "sens": self.dev.cfg["sens"]})
        self.changed()
        self.setup.select(None)

    def remove(self, item):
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

    def set_sens(self, sens):
        """Thanh trượt hoặc ô số ở màn cài nút. 0: giữ số cũ."""
        look = self._item("look")
        if look and self.state == "edit":
            sens = max(gk.SENS_MIN, min(gk.SENS_MAX, sens)) if sens else look["sens"]
            if sens != look["sens"]:
                look["sens"] = sens
                self.save()
                self.setup.draw()
            self.panel.show_sens(sens)

    def set_menu(self, on):
        """Bật/tắt tự hiện chuột cho nút đang chọn."""
        if self.state == "edit" and self.setup.picked:
            self.setup.picked["menu"] = on
            self.save()
            self.say(self.hint)
            self.setup.draw()

    def add_sens(self, step):
        look = self._item("look")
        if look:
            self.set_sens(max(gk.SENS_MIN, look["sens"] + step))

    def _keep_sens(self) -> bool:
        """Người chơi vừa bấm phím chỉnh độ nhạy: lưu lại. Trả về True nếu có đổi."""
        look = self.player.look
        if not look or look["sens"] == self.sens:
            return False
        self.sens = look["sens"]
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
        sens = look and look["sens"]
        text = HINTS[hint].format(sens=sens)
        menus = [gk.key_name(i["vk"]) for i in self.layout if i["type"] == "tap" and i.get("vk") and gk.is_menu(i)]
        if hint == "play_look" and menus:
            text += f"\nPhím {', '.join(menus)}: mở ra thì chuột tự hiện, bấm lại thì khoá chuột."
        picked = self.setup.picked
        p.show(text, self.state == "edit", sens, gk.is_menu(picked) if look and picked and picked["type"] == "tap" else None)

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
            if self._keep_sens():
                self.say("sens")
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
        self.panel.withdraw()

    def close(self):
        self._stop_player()
        self.closed = True
        if self.hide_hint:
            self.setup.after_cancel(self.hide_hint)
        self.setup.destroy()
        self.panel.destroy()
        if not self.loading.is_set():
            threading.Thread(target=self.link.close, daemon=True).start()
