# -*- coding: utf-8 -*-
"""Desk pet: the pet, its actions, winter decorations made from the hand-drawn elements,
and the bridge to the web control panel."""
import os
import io
import re
import sys
import json
import math
import time
import base64
import random
import datetime
import threading
import traceback
import subprocess
import tkinter as tk
from tkinter import filedialog

from PIL import Image, ImageTk, ImageOps

from . import winapi as W
from . import art
from . import actions as ACT
from . import chat as CHAT
from .server import PanelServer

FROZEN = getattr(sys, "frozen", False)
CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES_DIR = getattr(sys, "_MEIPASS", CODE_DIR)
APP_DIR = os.environ.get("DESKPET_HOME") or (os.path.dirname(sys.executable) if FROZEN else CODE_DIR)
os.makedirs(APP_DIR, exist_ok=True)
PETS_DIR = os.path.join(RES_DIR, "pets")
ASSETS_DIR = os.path.join(RES_DIR, "assets")
PANEL_HTML = os.path.join(RES_DIR, "panel", "panel.html")
CONFIG_PATH = os.path.join(APP_DIR, "pet_config.json")
NOTES_PATH = os.path.join(APP_DIR, "pet_notes.txt")
LOG_PATH = os.path.join(APP_DIR, "pet_error.log")
CUSTOM_DIR = os.path.join(APP_DIR, "my_pets")
AVATAR_PATH = os.path.join(APP_DIR, "avatar.png")
MAIN_SCRIPT = os.environ.get("DESKPET_SCRIPT") or os.path.join(CODE_DIR, "desk_pet.py")


def log_error(*exc):
    try:
        if not exc:
            exc = sys.exc_info()
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S]\n") + "".join(traceback.format_exception(*exc)) + "\n")
    except Exception:
        pass


# ------------------------------------------------------------------ what the pet says
SAY = {
    "greet_morning": ("早上好！{name} 来陪你啦~", "Good morning! {name} is here~"),
    "greet_afternoon": ("下午好！{name} 来陪你啦~", "Good afternoon! {name} is here~"),
    "greet_evening": ("晚上好！{name} 来陪你啦~", "Good evening! {name} is here~"),
    "greet_night": ("这么晚还在忙呀…{name} 陪着你", "Up so late… {name} is with you"),
    "tip": ("双击我打开控制面板~", "Double-click me for the control panel~"),
    "drag": ("哇——放我下来！", "Whoa — put me down!"),
    "land": ("哎哟！", "Oof!"),
    "woke": ("唔…被你叫醒了", "Mm… you woke me up"),
    "yum_start": ("开饭啦~", "Snack time~"),
    "yum": ("好吃！谢谢~", "Yum! Thank you~"),
    "full": ("吃不下啦~", "I'm full~"),
    "hungry": ("肚子饿了…喂喂我嘛", "I'm hungry… feed me?"),
    "caught": ("抓到雪花啦！", "Caught a snowflake!"),
    "gift": ("哇！是礼物！", "Wow, a present!"),
    "night": ("已经很晚了，早点睡吧~", "It's late, sleep soon~"),
    "climb": ("上来看看你在忙什么~", "Let me see what you're doing~"),
    "pomo_start": ("开始专注！我不吵你~", "Focus time! I'll be quiet~"),
    "pomo_work_done": ("专注完成！休息 {m} 分钟吧~", "Done! Take a {m}-min break~"),
    "pomo_break_done": ("休息结束，继续加油！", "Break's over, let's go!"),
    "water": ("该喝口水啦~", "Time for some water~"),
    "stand": ("起来走走，伸个懒腰吧！", "Stand up and stretch!"),
    "reminder": ("提醒：{text}", "Reminder: {text}"),
    "xmas": ("圣诞快乐！", "Merry Christmas!"),
    "c_poke": ("{name} 戳了戳你！", "{name} poked you!"),
    "c_voice": ("{name} 发来一段语音（{s} 秒）", "{name} sent a voice message ({s}s)"),
    "c_image": ("{name} 发来一张图片", "{name} sent a picture"),
    "c_sticker": ("{name} 发来一个贴纸", "{name} sent a sticker"),
    "c_text": ("{name}：{text}", "{name}: {text}"),
}
LINES = {
    "zh": ["今天也要加油哦！", "我在这里陪着你~", "眼睛累了吗？看看远处吧", "下雪啦，好漂亮~", "好冷…抱抱",
           "你今天喝水了吗？", "{name} 最喜欢你啦", "坐直一点，别驼背哦", "休息一下也没关系的", "冬天要穿暖和一点"],
    "en": ["You're doing great today!", "I'm right here with you~", "Tired eyes? Look far away for a bit",
           "It's snowing, so pretty~", "So cold… hug?", "Had water today?", "{name} likes you the most",
           "Sit up straight~", "It's okay to take a break", "Stay warm this winter"],
}
PAT = {"zh": ["嘿嘿~", "好舒服~", "再摸摸~", "蹭蹭~"], "en": ["Hehe~", "That's nice~", "More pats~", "*snuggles*"]}

DEFAULTS = {
    "lang": "zh", "pet_name": "团团", "character": "p01", "pet_size": 64,
    "theme": "winter", "caps": True, "sparkles": True, "drift": True, "tree": True,
    "snowfall": False, "snow_amount": 12, "climb": True, "hide_fullscreen": True,
    "walk": True, "play": True, "quiet": False, "sound": True, "compat": False,
    "pomo_work": 25, "pomo_break": 5, "water_every": 45, "stand_every": 60,
    "lines": [], "custom_reminders": [], "custom_pets": [], "outfits": [], "wearing": {}, "avatar": "",
    "launch": [{"name": "记事本 Notepad", "target": "notepad.exe"},
               {"name": "文件管理器 Explorer", "target": "explorer.exe"},
               {"name": "Bilibili", "target": "https://www.bilibili.com"},
               {"name": "YouTube", "target": "https://www.youtube.com"}],
    "hunger": 80, "mood": 80, "pomo_today": {"date": "", "count": 0}, "pos": None,
}
SETTABLE = {
    "pet_name": str, "pet_size": (int, 36, 160), "theme": ("winter", "none"),
    "caps": bool, "sparkles": bool, "drift": bool, "tree": bool, "snowfall": bool,
    "snow_amount": (int, 4, 30), "climb": bool, "hide_fullscreen": bool, "walk": bool, "play": bool,
    "quiet": bool, "sound": bool, "compat": bool, "pomo_work": (int, 1, 180), "pomo_break": (int, 1, 60),
    "water_every": (int, 0, 240), "stand_every": (int, 0, 240), "lang": ("zh", "en"),
}
ASSET_NAMES = None


def load_config():
    cfg = json.loads(json.dumps(DEFAULTS))
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            for k, v in json.load(f).items():
                if k in cfg:
                    cfg[k] = v
    except FileNotFoundError:
        pass
    except Exception:
        log_error()
    if not re.fullmatch(r"(p\d+|c_\d+)", str(cfg.get("character"))):
        cfg["character"] = "p01"
    return cfg


# ------------------------------------------------------------------ a see-through window we paint onto
KEY = "#010203"


class Surface:
    def __init__(self, master, clickthrough=False, compat=False):
        self.win = w = tk.Toplevel(master)
        w.overrideredirect(True)
        w.configure(bg=KEY)
        w.geometry("1x1+-32000+-32000")
        try:
            w.attributes("-topmost", True)
        except tk.TclError:
            pass
        w.update_idletasks()
        self.hwnd = W.toplevel_hwnd(w)
        self.size = None
        self.pos = None
        self.hidden = True
        self.layered = False
        self.photo = None
        if W.IS_WIN and not compat:
            try:
                W.make_layered(self.hwnd, clickthrough)
                self.painter = W.LayeredPainter(self.hwnd)
                self.layered = True
            except Exception:
                log_error()
        if not self.layered:
            try:
                w.attributes("-transparentcolor", KEY)
            except tk.TclError:
                pass
            self.label = tk.Label(w, bg=KEY, bd=0, highlightthickness=0)
            self.label.pack()

    def show(self, img, x, y):
        x, y = int(x), int(y)
        w, h = img.size
        if self.layered:
            if (w, h) != self.size:
                self.win.geometry("%dx%d+%d+%d" % (w, h, x, y))
            try:
                self.painter.paint(art.premul_bgra(img), w, h, x, y)
            except Exception:
                log_error()
        else:
            flat = Image.new("RGB", img.size, (1, 2, 3))
            flat.paste(img.convert("RGB"), mask=img.split()[3].point(lambda v: 255 if v > 110 else 0))
            self.photo = ImageTk.PhotoImage(flat)
            self.label.config(image=self.photo)
            self.win.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self.size, self.pos, self.hidden = (w, h), (x, y), False

    def move(self, x, y):
        x, y = int(x), int(y)
        if (x, y) == self.pos and not self.hidden:
            return
        if self.layered:
            W.move_window(self.hwnd, x, y)
        else:
            self.win.geometry("+%d+%d" % (x, y))
        self.pos, self.hidden = (x, y), False

    def hide(self):
        if not self.hidden:
            if self.layered:
                W.move_window(self.hwnd, -32000, -32000)
            else:
                self.win.geometry("+-32000+-32000")
            self.hidden = True

    def top(self):
        W.keep_on_top(self.hwnd)


# ------------------------------------------------------------------ winter decorations (hand-drawn elements)
class Decor:
    def __init__(self, app):
        self.app = app
        self.caps = []
        self.cap_cache = {}
        self.segments = []          # (hwnd, x1, x2, top)
        self.ground = self.scene = None
        self.ground_key = None
        self.sparkles = []
        self.flakes = []
        self.hidden = False
        self.n = 0

    @property
    def on(self):
        return self.app.cfg["theme"] == "winter" and not self.hidden

    def cap_h(self):
        return int(20 * self.app.k)

    def scan(self):
        a = self.app
        k = a.k
        L, T, R, B = a.wa
        ch = self.cap_h()
        segs, above = [], []
        for hwnd, (l, t, r, b), maxed in W.visible_windows():
            if not maxed and T + 6 < t < B - 60:
                band_top, band_bot = t - ch, t + 3
                parts = [(max(l, L), min(r, R))]
                for al, at, ar, ab in above:
                    if at < band_bot and ab > band_top:
                        nxt = []
                        for x1, x2 in parts:
                            if ar <= x1 or al >= x2:
                                nxt.append((x1, x2))
                            else:
                                if al > x1:
                                    nxt.append((x1, al))
                                if ar < x2:
                                    nxt.append((ar, x2))
                        parts = nxt
                for x1, x2 in parts:
                    if x2 - x1 >= 80 * k:
                        segs.append((hwnd, x1, x2, t))
            above.append((l, t, r, b))
        self.segments = segs

    def cap_img(self, width, holly):
        key = (width, holly)
        img = self.cap_cache.get(key)
        if img is None:
            if len(self.cap_cache) > 40:
                self.cap_cache.clear()
            img = self.cap_cache[key] = art.snow_strip(self.app.assets, width, self.cap_h(), seed=width, holly=holly)
        return img

    def place_caps(self):
        want = self.segments if (self.on and self.app.cfg["caps"]) else []
        while len(self.caps) < min(len(want), 14):
            self.caps.append(self.app.make_surface(clickthrough=True))
        overlap = int(self.cap_h() * 0.18)
        for i, cap in enumerate(self.caps):
            if i < len(want):
                hwnd, x1, x2, t = want[i]
                w = int(x2 - x1)
                r = W.window_rect(hwnd)
                holly = bool(r) and abs(r[0] - x1) < 4             # holly only on the real top-left corner
                img = self.cap_img(w, holly)
                y = t - img.height + overlap
                if cap.size == img.size and getattr(cap, "key", None) == (w, holly) and not cap.hidden:
                    cap.move(x1, y)
                else:
                    cap.show(img, x1, y)
                    cap.key = (w, holly)
            else:
                cap.hide()

    def place_ground(self):
        a = self.app
        k = a.k
        L, T, R, B = a.wa
        if self.on and a.cfg["drift"]:
            key = (L, B, R)
            if self.ground is None:
                self.ground = a.make_surface(clickthrough=True)
            if key != self.ground_key:
                img = art.snow_strip(a.assets, R - L, int(26 * k), seed=3)
                self.ground.show(img, L, B - img.height + int(6 * k))
                self.ground_key = key
        elif self.ground:
            self.ground.hide()
            self.ground_key = None
        if self.on and a.cfg["tree"]:
            if self.scene is None:
                self.scene = a.make_surface(clickthrough=True)
                self.scene_img = art.ground_scene(a.assets, int(54 * k))
            if self.scene.hidden or self.scene.pos != (L + int(14 * k), B - self.scene_img.height - int(8 * k)):
                self.scene.show(self.scene_img, L + int(14 * k), B - self.scene_img.height - int(8 * k))
        elif self.scene:
            self.scene.hide()

    def animate_sparkles(self, now):
        a = self.app
        k = a.k
        want = 6 if (self.on and a.cfg["sparkles"]) else 0
        names = ["sparkle_gold", "sparkle_blue", "sparkle_small", "star", "flake_small"]
        while len(self.sparkles) < want:
            n = random.choice(names)
            size = int({"star": 11, "flake_small": 12, "sparkle_small": 9}.get(n, 15) * k)
            img = a.assets.h(n, size)
            self.sparkles.append({"s": a.make_surface(clickthrough=True), "frames": art.twinkle_frames(img),
                                  "i": 0, "wait": now + random.uniform(0, 4)})
        L, T, R, B = a.wa
        for i, sp in enumerate(self.sparkles):
            s = sp["s"]
            if i >= want or now < sp["wait"]:
                s.hide()
                continue
            if sp["i"] == 0:
                band = random.random()
                if band < 0.5:
                    sp["xy"] = (random.uniform(L + 30, R - 30), random.uniform(T + 6, T + 110 * k))
                elif band < 0.75:
                    sp["xy"] = (random.uniform(L + 4, L + 80 * k), random.uniform(T + 40, B - 160 * k))
                else:
                    sp["xy"] = (random.uniform(R - 80 * k, R - 24), random.uniform(T + 40, B - 160 * k))
            s.show(sp["frames"][sp["i"]], *sp["xy"])
            sp["i"] += 1
            if sp["i"] >= len(sp["frames"]):
                sp["i"] = 0
                sp["wait"] = now + random.uniform(1.5, 6)
                s.hide()

    def animate_flakes(self):
        a = self.app
        k = a.k
        want = int(a.cfg["snow_amount"]) if (self.on and a.cfg["snowfall"]) else 0
        L, T, R, B = a.wa
        while len(self.flakes) < want:
            name = random.choice(["flake_small", "flake_small", "snowflake"])
            img = a.assets.h(name, int(random.uniform(9, 15) * k))
            frames = art.spin_frames(img, 12)
            s = a.make_surface(clickthrough=True)
            self.flakes.append({"s": s, "frames": frames, "i": random.randrange(12), "x": random.uniform(L, R),
                                "y": random.uniform(T - 300, B), "vy": random.uniform(0.5, 1.2) * k,
                                "ph": random.uniform(0, 6.3), "amp": random.uniform(0.3, 0.9) * k})
        for i, f in enumerate(self.flakes):
            if i >= want:
                f["s"].hide()
                continue
            f["y"] += f["vy"]
            f["ph"] += 0.04
            f["x"] += math.sin(f["ph"]) * f["amp"]
            if f["y"] > B:
                f["y"], f["x"] = T - random.uniform(10, 200), random.uniform(L, R)
            if self.n % 4 == 0:
                f["i"] = (f["i"] + 1) % 12
                f["s"].show(f["frames"][f["i"]], f["x"], f["y"])
            else:
                f["s"].move(f["x"], f["y"])

    def hide_all(self):
        for s in self.caps + [sp["s"] for sp in self.sparkles] + [f["s"] for f in self.flakes]:
            s.hide()
        for s in (self.ground, self.scene):
            if s:
                s.hide()
        self.ground_key = None

    def tick(self, now):
        self.n += 1
        if self.n % 3 == 0:
            try:
                self.scan()
            except Exception:
                log_error()
            if self.on:
                self.place_caps()
        if not self.on:
            if self.n % 25 == 0:
                self.hide_all()
            return
        if self.n % 3 == 0:
            self.place_ground()
        if self.n % 2 == 0:
            self.animate_sparkles(now)
        self.animate_flakes()

    def surfaces(self):
        return self.caps + [sp["s"] for sp in self.sparkles] + [f["s"] for f in self.flakes] + \
            [x for x in (self.ground, self.scene) if x]


# ------------------------------------------------------------------ the app
class PetApp:
    def __init__(self):
        self.cfg = load_config()
        if "--compat" in sys.argv:
            self.cfg["compat"] = True
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.report_callback_exception = log_error
        self.k = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.wa = W.work_area(self.root)
        self.screen = W.screen_size(self.root)
        self.assets = art.Assets(ASSETS_DIR)
        self.pool = []
        now = time.time()

        self.pet = Surface(self.root, clickthrough=False, compat=self.cfg["compat"])
        for ev, fn in (("<ButtonPress-1>", self.on_press), ("<B1-Motion>", self.on_motion),
                       ("<ButtonRelease-1>", self.on_release), ("<Double-Button-1>", lambda e: self.toggle_panel()),
                       ("<Button-3>", self.on_menu)):
            self.pet.win.bind(ev, fn)

        self.decor = Decor(self)
        self.state = "idle"
        self.state_until = now + 3
        self.facing = -1
        self.falling = False
        self.vy = 0.0
        self.surface_hwnd = None
        self.surface_left = 0
        self.lost = 0
        self.leap = None
        self.action = None
        self.pillow = None
        self.next_leap = now + random.uniform(15, 30)
        self.next_play = now + random.uniform(8, 16)
        self.press = None
        self.dragged = False
        self.jump_start = 0.0
        self.happy_until = 0.0
        self.bubble = None
        self.bubble_img = None
        self.particles = []
        self.pimg = {}
        self.last_touch = now
        self.next_chat = now + random.uniform(60, 120)
        self.next_zzz = 0.0
        self.next_water = self.next_stand = None
        self.last_save = now
        self.secs = 0
        self.cpu = 0.0
        self.brightness = None
        self.pomo = {"phase": "idle", "end": 0.0, "paused": False, "left": 0.0}
        self.hidden_full = False
        self.panel_seen = 0.0
        self.panel_close = False
        self.panel_goto = None
        self.thumbs = {}
        self.tcache = {}
        self.load_pet()
        pos = self.cfg.get("pos")
        L, T, R, B = self.wa
        self.fx = float(pos[0]) if pos and L < pos[0] < R else float(R - 140 * self.k)
        self.fy = float(self.ground_y())

        self.server = PanelServer(self, PANEL_HTML)
        self.chat = CHAT.Chat(APP_DIR, self.cfg, self.server.bridge.q.put, self.on_chat)
        self.chat.start()
        self.chat_bubble_until = 0.0
        self.bubble_pic = None
        threading.Thread(target=self._read_brightness, daemon=True).start()
        self.root.after(500, self.greet)
        self.tick()
        self.second_tick()

    # ---------------------------------------------------------- helpers for actions
    def make_surface(self, clickthrough=True):
        if self.pool:
            return self.pool.pop()
        return Surface(self.root, clickthrough=clickthrough, compat=self.cfg["compat"])

    def free_surface(self, s):
        s.hide()
        self.pool.append(s)

    def support_bounds(self):
        if self.surface_hwnd:
            for h, x1, x2, t in self.decor.segments:
                if h == self.surface_hwnd and x1 - 6 <= self.fx <= x2 + 6:
                    return x1, x2
            r = W.window_rect(self.surface_hwnd)
            if r:
                return r[0], r[2]
        return self.wa[0], self.wa[2]

    def happy(self, secs=1.2):
        self.happy_until = time.time() + secs

    def fed(self):
        self.cfg["hunger"] = min(100, self.cfg["hunger"] + 30)
        self.cfg["mood"] = min(100, self.cfg["mood"] + 5)
        self.say(self.t("yum"), 2.5)
        self.burst("heart", 3)
        self.happy(1.2)

    def t(self, key, **kw):
        s = SAY[key][0 if self.cfg["lang"] == "zh" else 1]
        return s.format(**kw) if kw else s

    def say(self, text, secs=4.0, important=False, pic=None):
        if self.cfg["quiet"] and not important:
            return
        self.bubble = (text.replace("{name}", self.cfg["pet_name"]) if not pic else text, time.time() + secs)
        self.bubble_pic = pic
        self.bubble_img = None

    # ---------------------------------------------------------- 传声筒 (messages from friends)
    def on_chat(self, code, m):
        room = self.chat.room(code) or {}
        who = m.get("name", "?")
        if room.get("kind") == "group" and room.get("title"):
            who = "%s·%s" % (room["title"], who)
        kind = m.get("kind")
        self.chat_bubble_until = time.time() + 9
        if self.cfg["sound"]:
            W.play_sound("pop")
        if kind == "poke":
            self.say(self.t("c_poke", name=who), 5, True)
            self.start_action("poked")
            return
        if self.state in ("idle", "walk", "sleep"):
            self.start_action("mail")
        if kind == "text":
            self.say(self.t("c_text", name=who, text=m.get("text", "")[:80]), 9, True)
        elif kind == "sticker":
            self.say(self.t("c_sticker", name=who), 7, True, pic=self.assets.get(m.get("text", "")))
        elif kind == "voice":
            self.say(self.t("c_voice", name=who, s=int(round(m.get("dur", 0)))), 8, True)
            if self.chat.c.get("autoplay", True):
                def play():
                    try:
                        path = self.chat.fetch_media(code, m["id"], m.get("mime"))
                        W.play_wav(path)
                    except Exception:
                        log_error()
                threading.Thread(target=play, daemon=True).start()
        elif kind == "image":
            self.say(self.t("c_image", name=who), 8, True)

            def get():
                try:
                    path = self.chat.fetch_media(code, m["id"], m.get("mime"))
                    pic = Image.open(path).convert("RGBA")
                    self.server.bridge.q.put(lambda: self.say(self.t("c_image", name=who), 8, True, pic=pic))
                except Exception:
                    log_error()
            threading.Thread(target=get, daemon=True).start()

    # ---------------------------------------------------------- pets, outfits, avatar
    def builtin_pets(self):
        try:
            with open(os.path.join(PETS_DIR, "pets.json"), encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            log_error()
            return []

    def character_list(self):
        out = [{"id": p["id"], "name": p[self.cfg["lang"]], "custom": False} for p in self.builtin_pets()]
        out += [{"id": p["id"], "name": p["name"], "custom": True} for p in self.cfg["custom_pets"]]
        return out

    def base_path(self, cid):
        if cid.startswith("c_"):
            for p in self.cfg["custom_pets"]:
                if p["id"] == cid:
                    return os.path.join(CUSTOM_DIR, p["file"])
            return None
        if re.fullmatch(r"p\d+", cid or ""):
            return os.path.join(PETS_DIR, cid + ".png")
        return None

    def outfit_path(self, oid):
        for o in self.cfg["outfits"]:
            if o["id"] == oid:
                return os.path.join(CUSTOM_DIR, o["file"])
        return None

    def pet_image(self, cid, dressed=True):
        path = None
        if dressed:
            oid = self.cfg["wearing"].get(cid)
            if oid:
                path = self.outfit_path(oid)
        if not path or not os.path.exists(path):
            path = self.base_path(cid)
        if not path or not os.path.exists(path):
            return None
        im = Image.open(path).convert("RGBA")
        bb = im.getbbox()
        return im.crop(bb) if bb else im

    def load_pet(self):
        cid = self.cfg["character"]
        img = self.pet_image(cid) or self.pet_image("p01")
        if img is None:
            img = art.square_thumb(self.assets.get("heart") or Image.new("RGBA", (64, 64), (255, 150, 170, 255)), 64)
        k = self.k
        h = int(self.cfg["pet_size"] * k)
        sprite = art.fit_h(img, h)
        self.sprite = sprite                                         # drawings look left; mirrored to look right
        sc = sprite.height / float(img.height)
        rig = None
        if not self.cfg["wearing"].get(cid):
            for p in self.builtin_pets():
                if p["id"] == cid and "tail" in p:
                    rig = {"neck": [p["neck"][0] * sc, p["neck"][1] * sc],
                           "tail": [[v * sc for v in p["tail"][0]], [v * sc for v in p["tail"][1]]],
                           "paws": [[v * sc for v in q] for q in p["paws"]]}
        self.rig = rig or art.default_rig(sprite.width, sprite.height)
        self.pcache = {}
        self.pet_h = sprite.height
        diag = int(math.hypot(sprite.width, sprite.height))
        self.win_w = max(int(220 * k), diag + int(40 * k))
        self.bubble_room = int(170 * k)
        self.win_h = sprite.height + self.bubble_room + int(34 * k)
        self.tcache = {}
        self.thumbs.clear()
        self.pcache = {}

    # ---------------------------------------------------------- greeting & reminders
    def greet(self):
        h = datetime.datetime.now().hour
        d = datetime.date.today()
        key = ("greet_night" if h < 5 or h >= 23 else "greet_morning" if h < 12
               else "greet_afternoon" if h < 18 else "greet_evening")
        self.say(self.t("xmas") if (d.month == 12 and d.day in (24, 25)) else self.t(key, name=self.cfg["pet_name"]),
                 5, True)
        self.jump()
        self.root.after(6000, lambda: self.say(self.t("tip"), 5))

    def notify(self, text, sound="remind"):
        self.wake()
        self.say(text, 10, True)
        self.happy(2.5)
        self.jump()
        if self.cfg["sound"]:
            W.play_sound(sound)

    # ---------------------------------------------------------- interactions
    def touch(self):
        self.last_touch = time.time()

    def jump(self):
        self.jump_start = time.time()

    def burst(self, kind="heart", n=3, side=0, at=None):
        k = self.k
        for _ in range(n):
            if at:
                x, y = at[0] + random.uniform(-8, 8) * k, at[1]
            elif side:
                x, y = side * random.uniform(14, 26) * k, -random.uniform(4, 14) * k
            else:
                x, y = random.uniform(-24, 24) * k, -self.pet_h * random.uniform(0.4, 0.8)
            heavy = kind in ("crumb", "snow")
            self.particles.append({"kind": kind, "x": x, "y": y,
                                   "vx": (side or random.uniform(-1, 1)) * random.uniform(0.6, 1.8) * k if heavy else 0,
                                   "vy": -random.uniform(1.5, 3.0) * k if heavy else -random.uniform(0.7, 1.4) * k,
                                   "g": 0.18 * k if heavy else 0, "life": 1.0, "ph": random.uniform(0, 6)})

    def stop_action(self):
        if self.action:
            self.action.finish()
            self.action = None

    def start_action(self, name, **kw):
        if self.state == "drag" or self.falling or self.leap:
            return False
        self.wake()
        self.stop_action()
        cls = ACT.ACTIONS.get(name)
        if not cls:
            return False
        try:
            self.action = cls(self, **kw)
        except Exception:
            log_error()
            self.action = None
            return False
        self.state = "act"
        self.touch()
        return True

    def wake(self):
        if self.state == "sleep":
            self.state = "idle"
            self.state_until = time.time() + 3
        if self.pillow:
            self.pillow.remove()
            self.pillow = None

    def go_sleep(self):
        self.stop_action()
        self.state = "sleep"
        if self.pillow is None and self.cfg["theme"] == "winter":
            self.pillow = ACT.Prop(self, "cloud", 22 * self.k, self.fx - self.facing * 24 * self.k, self.fy)
            self.pillow.draw()

    def pat(self):
        self.touch()
        if self.bubble and time.time() < self.chat_bubble_until:
            self.chat_bubble_until = 0
            self.bubble = None
            self.open_panel("chat")
            return
        if self.state == "sleep":
            self.wake()
            self.say(self.t("woke"), 3)
            return
        self.cfg["mood"] = min(100, self.cfg["mood"] + 3)
        self.happy(1.2)
        self.burst("heart")
        if random.random() < 0.4:
            self.say(random.choice(PAT[self.cfg["lang"]]), 2)

    def feed(self, food=None):
        if self.cfg["hunger"] >= 95:
            self.say(self.t("full"), 3)
            return
        self.start_action("eat", food=food)

    def toggle_sleep(self):
        self.touch()
        if self.state == "sleep":
            self.wake()
            self.say(self.t("woke"), 3)
        else:
            self.go_sleep()

    def on_press(self, e):
        self.press = (e.x_root, e.y_root, self.fx, self.fy)
        self.dragged = False

    def on_motion(self, e):
        if not self.press:
            return
        dx, dy = e.x_root - self.press[0], e.y_root - self.press[1]
        if not self.dragged and abs(dx) + abs(dy) > 6:
            self.dragged = True
            self.stop_action()
            self.wake()
            self.state = "drag"
            self.leap = None
            self.falling = False
            self.surface_hwnd = None
            self.say(self.t("drag"), 2)
        if self.dragged:
            self.fx = self.press[2] + dx
            self.fy = self.press[3] + dy

    def on_release(self, e):
        if self.dragged:
            self.state = "idle"
            self.state_until = time.time() + 3
            self.falling = True
            self.vy = 0.0
            self.touch()
        elif self.press:
            self.pat()
        self.press = None
        self.dragged = False

    def on_menu(self, e):
        zh = self.cfg["lang"] == "zh"
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="打开控制面板" if zh else "Open control panel", command=self.open_panel)
        m.add_command(label="喂食" if zh else "Feed", command=self.feed)
        m.add_command(label="陪它玩" if zh else "Play", command=lambda: self.start_action(random.choice(["toy", "snowflake", "gift"])))
        m.add_command(label=("取消安静模式" if self.cfg["quiet"] else "安静模式") if zh else
                      ("Quiet mode off" if self.cfg["quiet"] else "Quiet mode"),
                      command=lambda: self.set_value("quiet", not self.cfg["quiet"]))
        m.add_separator()
        m.add_command(label="退出" if zh else "Quit", command=self.quit)
        try:
            if W.IS_WIN:
                W.user32.SetForegroundWindow(self.pet.hwnd)
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # ---------------------------------------------------------- pomodoro
    def pomo_left(self):
        p = self.pomo
        if p["phase"] == "idle":
            return int(self.cfg["pomo_work"]) * 60
        if p["paused"]:
            return max(0, p["left"])
        return max(0, p["end"] - time.time())

    def pomo_phase(self, phase):
        mins = int(self.cfg["pomo_work" if phase == "work" else "pomo_break"])
        self.pomo.update(phase=phase, end=time.time() + mins * 60, paused=False, left=0)

    def pomo_toggle(self):
        p = self.pomo
        if p["phase"] == "idle":
            self.pomo_phase("work")
            self.say(self.t("pomo_start"), 3, True)
        elif p["paused"]:
            p["end"] = time.time() + p["left"]
            p["paused"] = False
        else:
            p["left"] = p["end"] - time.time()
            p["paused"] = True

    def pomo_count(self):
        today = datetime.date.today().isoformat()
        if self.cfg["pomo_today"].get("date") != today:
            self.cfg["pomo_today"] = {"date": today, "count": 0}
        return self.cfg["pomo_today"]["count"]

    def update_pomo(self, now):
        p = self.pomo
        if p["phase"] == "idle" or p["paused"] or now < p["end"]:
            return
        if p["phase"] == "work":
            self.pomo_count()
            self.cfg["pomo_today"]["count"] += 1
            self.notify(self.t("pomo_work_done", m=self.cfg["pomo_break"]), "done")
            self.pomo_phase("break")
            self.save()
        else:
            self.notify(self.t("pomo_break_done"), "done")
            p["phase"] = "idle"

    def check_reminders(self, now):
        for key, nxt, msg in (("water_every", "next_water", "water"), ("stand_every", "next_stand", "stand")):
            every = int(self.cfg.get(key) or 0)
            if every <= 0:
                setattr(self, nxt, None)
                continue
            due = getattr(self, nxt)
            if due is None:
                setattr(self, nxt, now + every * 60)
            elif now >= due:
                self.notify(self.t(msg))
                setattr(self, nxt, now + every * 60)
        for r in list(self.cfg["custom_reminders"]):
            if now >= r[0]:
                self.cfg["custom_reminders"].remove(r)
                self.notify(self.t("reminder", text=r[1]))
                self.save()

    # ---------------------------------------------------------- loops
    def second_tick(self):
        now = time.time()
        try:
            self.secs += 1
            self.cpu = W.cpu_percent()
            self.update_pomo(now)
            self.check_reminders(now)
            if self.secs % 180 == 0:
                self.cfg["hunger"] = max(0, self.cfg["hunger"] - 1)
            if self.secs % 240 == 0:
                self.cfg["mood"] = max(0, self.cfg["mood"] - 1)
            if self.secs % 5 == 0:
                self.wa = W.work_area(self.root)
                self.screen = W.screen_size(self.root)
            full = self.cfg["hide_fullscreen"] and W.foreground_is_fullscreen(*self.screen)
            if full != self.hidden_full:
                self.hidden_full = full
                self.decor.hidden = full
                if full:
                    self.stop_action()
                    self.pet.hide()
                    self.decor.hide_all()
            if self.state in ("idle", "walk") and not self.falling and not self.leap and now - self.last_touch > 300:
                self.go_sleep()
            if self.state not in ("sleep", "act") and not self.cfg["quiet"] and now >= self.next_chat:
                h = datetime.datetime.now().hour
                if self.cfg["hunger"] < 25:
                    self.say(self.t("hungry"), 4)
                elif (h >= 23 or h < 5) and random.random() < 0.5:
                    self.say(self.t("night"), 4)
                else:
                    custom = [x for x in self.cfg["lines"] if x.strip()]
                    self.say(random.choice(custom or LINES[self.cfg["lang"]]), 4)
                self.next_chat = now + random.uniform(90, 240)
            # keep the pet above everything, decorations underneath it
            for s in self.decor.surfaces():
                if not s.hidden:
                    s.top()
            if not self.pet.hidden:
                self.pet.top()
            if now - self.last_save > 60:
                self.save()
            if self.secs % 5 == 0:
                self.chat.save()
        except Exception:
            log_error()
        self.root.after(1000, self.second_tick)

    def tick(self):
        now = time.time()
        try:
            self.server.bridge.pump()
            if not self.hidden_full:
                self.decor.tick(now)
                pose = self.physics(now)
                self.animate()
                self.render(now, pose)
        except Exception:
            log_error()
        self.root.after(40, self.tick)

    # ---------------------------------------------------------- movement
    def ground_y(self):
        drift = self.cfg["theme"] == "winter" and self.cfg["drift"]
        return self.wa[3] - (int(26 * self.k * 0.55) if drift else 0)

    def sink(self):
        # stand ON the snow: feet sit a little below the top of the snow pile
        return int(self.decor.cap_h() * 0.62) if (self.cfg["theme"] == "winter" and self.cfg["caps"]) else 0

    def supports(self):
        L, T, R, B = self.wa
        out = [(None, L, R, self.ground_y())]
        if self.cfg["climb"]:
            out += [(h, x1, x2, t - self.sink()) for h, x1, x2, t in self.decor.segments]
        return out

    def start_fall(self):
        self.stop_action()
        self.falling = True
        self.vy = 0.0
        self.surface_hwnd = None

    def physics(self, now):
        k = self.k
        if self.state == "drag":
            return {"drag": True}
        if self.leap:
            lp = self.leap
            p = (now - lp["t0"]) / lp["dur"]
            if p >= 1:
                self.fx, self.fy = lp["x1"], lp["y1"]
                self.surface_hwnd = lp["hwnd"]
                self.surface_left = lp["left"]
                self.leap = None
                self.state = "idle"
                self.state_until = now + random.uniform(3, 6)
                self.happy(1.0)
                return None
            self.fx = lp["x0"] + (lp["x1"] - lp["x0"]) * p
            self.fy = lp["y0"] + (lp["y1"] - lp["y0"]) * p - lp["arc"] * 4 * p * (1 - p)
            return {"sx": 0.96, "sy": 1.06, "rot": -self.facing * 8 * math.sin(math.pi * p), "dy": 0}
        if self.falling:
            self.vy += 1.3 * k
            ny = self.fy + self.vy
            land = None
            for h, x1, x2, y in self.supports():
                if x1 - 4 <= self.fx <= x2 + 4 and self.fy - 2 <= y <= ny:
                    if land is None or y < land[3]:
                        land = (h, x1, x2, y)
            if land is None and ny >= self.ground_y():
                land = (None, 0, 0, self.ground_y())
            if land:
                self.fy = land[3]
                self.surface_hwnd = land[0]
                if land[0]:
                    r = W.window_rect(land[0])
                    self.surface_left = r[0] if r else 0
                if self.vy > 14 * k:
                    self.say(self.t("land"), 1.5)
                self.falling = False
                self.vy = 0
                self.jump_start = now - 0.3
            else:
                self.fy = ny
            return {"sx": 0.95, "sy": 1.07, "rot": math.sin(now * 18) * 6, "dy": 0}

        # standing on something
        if self.surface_hwnd:
            r = W.window_rect(self.surface_hwnd)
            if r is None or r[2] - r[0] < 50:
                self.start_fall()
                return None
            l, t, rr, b = r
            dl = l - self.surface_left
            self.fx += dl
            self.surface_left = l
            if dl and self.action:
                for p in self.action.props:
                    p.x += dl
            self.fy = t - self.sink()
            segs = [s for s in self.decor.segments if s[0] == self.surface_hwnd and s[1] - 6 <= self.fx <= s[2] + 6]
            self.lost = 0 if segs else self.lost + 1
            if self.lost > 4:
                self.start_fall()
                return None
            lo, hi = (segs[0][1], segs[0][2]) if segs else (l, rr)
        else:
            self.fy = self.ground_y()
            lo, hi = self.wa[0], self.wa[2]
        if self.pillow:
            self.pillow.y = self.fy
            self.pillow.draw()

        if self.state == "act" and self.action:
            pose = self.action.step(now)
            if pose is None:
                self.stop_action()
                self.state = "idle"
                self.state_until = now + random.uniform(3, 7)
                return None
            self.fx = min(max(self.fx, lo + 10 * k), hi - 10 * k)
            return pose
        if self.state == "act":
            self.state = "idle"

        margin = 22 * k
        if self.state == "walk":
            self.fx += self.facing * 1.5 * k
            if self.fx < lo + margin or self.fx > hi - margin:
                if self.surface_hwnd and random.random() < 0.35:
                    self.fx += self.facing * margin
                    self.start_fall()
                    return None
                self.facing = 1 if self.fx < lo + margin else -1
                self.fx = min(max(self.fx, lo + margin), hi - margin)
            if now >= self.state_until or self.cfg["quiet"] or not self.cfg["walk"]:
                self.state = "idle"
                self.state_until = now + random.uniform(3, 8)
            ph = now * 9
            return {"sx": 1, "sy": 1 - 0.03 * math.cos(2 * ph), "rot": math.sin(ph) * 4,
                    "dy": -abs(math.sin(ph)) * 4 * k}
        if self.state == "idle":
            if now >= self.next_leap:
                self.next_leap = now + random.uniform(25, 60)
                if self.cfg["climb"] and not self.cfg["quiet"] and self.try_leap(now):
                    return None
            if now >= self.next_play and self.cfg["play"] and not self.cfg["quiet"]:
                self.next_play = now + random.uniform(18, 45)
                name = ACT.pick_idle()
                if name == "eat" and self.cfg["hunger"] > 70:
                    name = "look"
                if self.start_action(name):
                    return None
            if now >= self.state_until:
                if self.cfg["walk"] and not self.cfg["quiet"] and random.random() < 0.55:
                    self.state = "walk"
                    self.facing = random.choice((-1, 1))
                    self.state_until = now + random.uniform(2, 6)
                else:
                    self.state_until = now + random.uniform(3, 8)
        return None

    def try_leap(self, now):
        segs = self.decor.segments
        if not segs:
            return False
        fg = W.foreground_window()
        cands = [s for s in segs if s[0] == fg] or segs[:3]
        cands = [s for s in cands if s[0] != self.surface_hwnd and s[2] - s[1] > 100 * self.k]
        if not cands:
            return False
        h, x1, x2, t = max(cands, key=lambda s: s[2] - s[1])
        tx = random.uniform(x1 + 40 * self.k, x2 - 40 * self.k)
        ty = t - self.sink()
        dist = math.hypot(tx - self.fx, ty - self.fy)
        r = W.window_rect(h)
        self.wake()
        self.leap = {"x0": self.fx, "y0": self.fy, "x1": tx, "y1": ty, "hwnd": h, "left": r[0] if r else 0,
                     "t0": now, "dur": 0.55 + min(1.0, dist / 1800), "arc": 70 * self.k + max(0, self.fy - ty) * 0.2}
        self.facing = 1 if tx > self.fx else -1
        self.say(self.t("climb"), 2.5)
        return True

    # ---------------------------------------------------------- drawing
    def animate(self):
        now = time.time()
        if self.state == "sleep" and now >= self.next_zzz:
            self.particles.append({"kind": "z", "x": -self.facing * 16 * self.k, "y": -self.pet_h * 0.7,
                                   "vx": 0, "vy": -0.6 * self.k, "g": 0, "life": 1.0, "ph": 0})
            self.next_zzz = now + 1.4
        for p in self.particles:
            p["vy"] += p["g"]
            p["y"] += p["vy"]
            p["x"] += p["vx"] + (math.sin(p["ph"]) * 0.35 if not p["g"] else 0)
            p["ph"] += 0.15
            p["life"] -= 0.025 if p["g"] else 0.02
        self.particles = [p for p in self.particles if p["life"] > 0 and p["y"] < 20 * self.k]
        if self.bubble and now > self.bubble[1]:
            self.bubble = None

    def particle_img(self, kind):
        if kind not in self.pimg:
            k = self.k
            src = {"heart": ("heart", 11), "star": ("star", 12), "sparkle": ("sparkle_gold", 13)}.get(kind)
            if src:
                im = self.assets.h(src[0], int(src[1] * k))
            elif kind == "note":
                im = art.note(int(11 * k))
            elif kind == "z":
                im = art.zzz(int(11 * k))
            elif kind == "crumb":
                im = art.dot(int(4 * k), (190, 128, 80, 255))
            else:
                im = art.dot(int(5 * k), (255, 255, 255, 255))
            self.pimg[kind] = im
        return self.pimg[kind]

    def base_pose(self, now):
        k = self.k
        if self.state == "sleep":
            return {"sx": 1.05, "sy": 0.93 + 0.012 * math.sin(now * 1.3), "rot": 0, "dy": 0}
        if self.state == "drag":
            return {"sx": 0.97, "sy": 1.05, "rot": math.sin(now * 14) * 12, "dy": 0}
        b = math.sin(now * 2.2)
        pose = {"sx": 1 - 0.01 * b, "sy": 1 + 0.018 * b, "rot": 0, "dy": 0}
        if now < self.happy_until:
            pose["dy"] = -abs(math.sin(now * 11)) * 6 * k
            pose["sy"] = 1 + 0.03 * abs(math.sin(now * 11))
        return pose

    def limbs(self, now, pose):
        """Head / paws / tail movement for the puppet warp (the picture is flat, so we bend parts of it)."""
        k = self.pet_h / 64.0
        L = {"tail": math.sin(now * 2.6) * 10, "paw0": 0, "paw1": 0, "head": math.sin(now * 0.8) * 2.5, "head_dy": 0}
        st = self.state
        walking = pose.get("walk") or st == "walk" or self.leap
        if st == "sleep":
            L.update(tail=math.sin(now * 0.8) * 3, head=7, head_dy=2 * k)
        elif st == "drag" or self.falling:
            L.update(tail=math.sin(now * 16) * 18, paw0=-5 * k, paw1=-5 * k, head=math.sin(now * 9) * 4)
        elif walking:
            ph = now * 9
            L.update(paw0=max(0, math.sin(ph)) * 9 * k, paw1=max(0, -math.sin(ph)) * 9 * k,
                     tail=math.sin(ph * 2) * 14, head=math.sin(ph) * 3)
        elif time.time() < self.happy_until:
            L.update(tail=math.sin(now * 14) * 20, head=math.sin(now * 6) * 5)
        name = self.action.name if (st == "act" and self.action) else None
        if name == "eat":
            lean = min(1.0, abs(pose.get("rot", 0)) / 10.0)
            L.update(head=-14 * lean, head_dy=4 * k * lean, tail=math.sin(now * 8) * 12)
        elif name == "dance":
            ph = now * math.pi / 0.4
            L.update(paw0=max(0, math.sin(ph)) * 10 * k, paw1=max(0, -math.sin(ph)) * 10 * k,
                     tail=math.sin(now * 12) * 22, head=math.sin(ph) * 8)
        elif name == "snowflake":
            L.update(head=9, head_dy=-2 * k, tail=math.sin(now * 5) * 14)
        elif name == "snow":
            L.update(paw0=abs(math.sin(now * 14)) * 9 * k, paw1=abs(math.cos(now * 14)) * 9 * k,
                     tail=math.sin(now * 10) * 16, head=-6)
        elif name == "gift":
            L.update(head=-math.sin(now * 8) * 6, tail=math.sin(now * 10) * 16)
        elif name == "stretch":
            L.update(paw0=6 * k, paw1=6 * k, head=-4, tail=18)
        elif name == "look":
            L.update(head=math.sin(now * 2.2) * 9)
        elif name == "toy" and pose.get("dy", 0) < -3:
            L.update(paw0=10 * k, paw1=10 * k, tail=20)
        return L

    def render(self, now, pose):
        k = self.k
        if pose is None or pose.get("drag"):
            pose = self.base_pose(now)
        jt = now - self.jump_start
        jump = -math.sin(math.pi * jt / 0.45) * 16 * k if 0 <= jt < 0.45 else 0
        sx, sy = round(pose.get("sx", 1), 2), round(pose.get("sy", 1), 2)
        rot = int(round(pose.get("rot", 0)))
        pivot = pose.get("pivot", "feet")
        limbs = self.limbs(now, pose)
        lk = (int(limbs["tail"] / 3) * 3, int(limbs["paw0"]), int(limbs["paw1"]), int(round(limbs["head"])),
              int(limbs["head_dy"]))
        body = self.pcache.get(lk)
        if body is None:
            if len(self.pcache) > 400:
                self.pcache.clear()
            warped, pad = art.puppet(self.sprite, self.rig, *lk)
            body = self.pcache[lk] = (warped, ImageOps.mirror(warped))
        key = (lk, self.facing, sx, sy, rot, pivot)
        res = self.tcache.get(key)
        if res is None:
            if len(self.tcache) > 400:
                self.tcache.clear()
            res = self.tcache[key] = art.transform(body[0] if self.facing < 0 else body[1], sx, sy, rot, pivot)
        img, feet = res
        Wd, Hd = self.win_w, self.win_h
        canvas = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
        base = Hd - int(2 * k)
        dy = int(pose.get("dy", 0) + jump)
        px = Wd // 2 - img.width // 2
        py = base - feet + dy
        canvas.alpha_composite(img, (px, max(-img.height + 1, py)) if py >= 0 else (px, 0))
        cx = Wd // 2
        for p in self.particles:
            pi = self.particle_img(p["kind"])
            if p["life"] < 0.6:
                pi = art.fade(pi, p["life"] / 0.6)
            x, y = int(cx + p["x"] - pi.width / 2), int(base + p["y"] - pi.height / 2)
            if 0 <= x < Wd - pi.width and 0 <= y < Hd - pi.height:
                canvas.alpha_composite(pi, (x, y))
        top = base - int(self.pet_h * sy) + dy - int(4 * k)
        if self.pomo["phase"] != "idle":
            left = int(self.pomo_left())
            icon = "Ⅱ" if self.pomo["paused"] else ("●" if self.pomo["phase"] == "work" else "☕")
            col = (217, 89, 95, 235) if self.pomo["phase"] == "work" else (108, 154, 110, 235)
            pl = art.pill("%s %02d:%02d" % (icon, left // 60, left % 60), col, k)
            top -= pl.height + int(2 * k)
            canvas.alpha_composite(pl, (cx - pl.width // 2, max(0, top)))
        if self.bubble:
            txt = self.bubble[0]
            if not self.bubble_img or self.bubble_img[0] != txt:
                self.bubble_img = (txt, art.bubble(txt, Wd - int(6 * k), k, image=self.bubble_pic))
            b = self.bubble_img[1]
            canvas.alpha_composite(b, (cx - b.width // 2, max(0, top - b.height)))
        self.pet.show(canvas, self.fx - Wd / 2, self.fy - Hd + int(2 * k))

    # ---------------------------------------------------------- panel (web page)
    def toggle_panel(self):
        self.touch()
        if time.time() - self.panel_seen < 3:
            self.panel_close = True
        else:
            self.open_panel()

    def open_panel(self, tab=None):
        self.panel_close = False
        url = self.server.url + ("&tab=" + tab if tab else "")
        if time.time() - self.panel_seen < 3 and tab:
            self.panel_goto = tab
            return
        edge = W.find_edge()
        k = self.k
        w, h = 470, 780
        x = int((self.fx / k) - w - 30)
        if x < self.wa[0] / k + 10:
            x = int(self.fx / k + 40)
        y = int(max(self.wa[1] / k + 10, self.wa[3] / k - h - 20))
        if edge:
            prof = os.path.join(os.environ.get("LOCALAPPDATA", APP_DIR), "DeskPet", "panel")
            try:
                subprocess.Popen([edge, "--app=" + url, "--window-size=%d,%d" % (w, h),
                                  "--window-position=%d,%d" % (x, y), "--user-data-dir=" + prof,
                                  "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"],
                                 creationflags=0x08000000 if W.IS_WIN else 0)
                return
            except Exception:
                log_error()
        import webbrowser
        webbrowser.open(url)

    def read_notes(self):
        try:
            with open(NOTES_PATH, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def _read_brightness(self):
        self.brightness = W.get_brightness()

    def panel_state(self):
        self.panel_seen = time.time()
        close, self.panel_close = self.panel_close, False
        goto, self.panel_goto = self.panel_goto, None
        c = self.cfg
        cur = c["character"]
        st = {"sleep": "sleep", "walk": "walk", "drag": "drag", "act": "play"}.get(self.state, "idle")
        if self.leap:
            st = "walk"
        elif st == "idle" and self.surface_hwnd:
            st = "climb"
        return {
            "close": close, "goto": goto, "chat": self.chat.summary(),
            "cfg": {k2: c[k2] for k2 in SETTABLE},
            "name": c["pet_name"], "character": cur, "characters": self.character_list(),
            "outfits": [{"id": o["id"], "name": o["name"]} for o in c["outfits"] if o["pet"] == cur],
            "wearing": c["wearing"].get(cur, ""), "avatar": c["avatar"],
            "hunger": c["hunger"], "mood": c["mood"], "state": st,
            "pomo": {"phase": self.pomo["phase"], "paused": self.pomo["paused"], "left": int(self.pomo_left()),
                     "total": int(c["pomo_work" if self.pomo["phase"] != "break" else "pomo_break"]) * 60,
                     "today": self.pomo_count()},
            "reminders": [{"i": i, "when": datetime.datetime.fromtimestamp(r[0]).strftime("%H:%M"), "text": r[1]}
                          for i, r in enumerate(c["custom_reminders"])],
            "launch": c["launch"], "lines": c["lines"],
            "sys": {"cpu": round(self.cpu), "mem": W.memory_info(), "bat": W.battery_info(), "disk": W.disk_info(),
                    "uptime": int(W.uptime_seconds()), "brightness": self.brightness},
            "autostart": W.IS_WIN and os.path.exists(W.startup_file()),
        }

    def png(self, im):
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return buf.getvalue()

    def thumb_png(self, kind, ident, size):
        size = max(24, min(256, size))
        key = (kind, ident, size, self.cfg["wearing"].get(ident) if kind == "pet" else 0,
               os.path.getmtime(AVATAR_PATH) if kind == "avatar" and os.path.exists(AVATAR_PATH) else 0,
               self.cfg["avatar"], self.cfg["character"])
        if key in self.thumbs:
            return self.thumbs[key]
        im = None
        if kind == "pet":
            im = self.pet_image(ident)
        elif kind == "bare":
            im = self.pet_image(ident, dressed=False)
        elif kind == "outfit":
            p = self.outfit_path(ident)
            im = Image.open(p).convert("RGBA") if p and os.path.exists(p) else None
        elif kind == "asset":
            if re.fullmatch(r"[a-z_]+", ident or ""):
                im = self.assets.get(ident)
                if im is not None:
                    if ident == "frame":
                        im = art.header_frame(im, 880)
                    else:
                        im = im.copy()
                        im.thumbnail((size, size), Image.LANCZOS)
                    data = self.png(im)
                    self.thumbs[key] = data
                    return data
        elif kind == "avatar":
            av = self.cfg["avatar"]
            if av == "custom" and os.path.exists(AVATAR_PATH):
                im = Image.open(AVATAR_PATH).convert("RGBA")
                im = ImageOps.fit(im, (size, size), Image.LANCZOS)
                data = self.png(im)
                self.thumbs[key] = data
                return data
            im = self.pet_image(av if re.fullmatch(r"(p\d+|c_\d+)", av or "") else self.cfg["character"])
        if im is None:
            return None
        data = self.png(art.square_thumb(im, size))
        self.thumbs[key] = data
        return data

    def set_value(self, key, val):
        spec = SETTABLE.get(key)
        if spec is None:
            return {"error": "not allowed"}
        if spec is bool:
            val = bool(val)
        elif spec is str:
            val = str(val).strip()[:20] or self.cfg[key]
        elif isinstance(spec, tuple) and spec[0] is int:
            val = max(spec[1], min(spec[2], int(val)))
        elif val not in spec:
            return {"error": "bad value"}
        self.cfg[key] = val
        if key == "pet_size":
            self.load_pet()
        if key in ("water_every", "stand_every"):
            setattr(self, "next_water" if key == "water_every" else "next_stand", None)
        if key == "quiet" and val:
            self.bubble = None
            self.stop_action()
            if self.state in ("walk", "act"):
                self.state = "idle"
        if key in ("theme", "caps", "drift", "tree", "sparkles", "snowfall"):
            self.decor.hide_all()
        self.save()
        return {"ok": True}

    def save_upload(self, data_url, max_side=512):
        m = re.match(r"data:image/\w+;base64,(.+)", data_url or "")
        if not m:
            return None
        img = Image.open(io.BytesIO(base64.b64decode(m.group(1)))).convert("RGBA")
        bb = img.getbbox()
        if not bb:
            return None
        img = img.crop(bb)
        img.thumbnail((max_side, max_side), Image.LANCZOS)
        return img

    def panel_action(self, d):
        a = d.get("a")
        c = self.cfg
        self.touch()
        if a == "set":
            return self.set_value(d.get("key"), d.get("value"))
        if a == "media":
            if d.get("key") in ("prev", "play", "next", "mute"):
                W.press_keys(d.get("key"))
        elif a == "volume":
            for _ in range(5):
                W.press_keys("vol_up" if d.get("dir", 1) > 0 else "vol_down")
        elif a == "brightness":
            self.brightness = int(d.get("value", 50))
            W.set_brightness(self.brightness)
        elif a == "pomo":
            op = d.get("op")
            if op == "toggle":
                self.pomo_toggle()
            elif op == "reset":
                self.pomo.update(phase="idle", paused=False)
            elif op == "skip" and self.pomo["phase"] != "idle":
                self.pomo.update(end=time.time(), paused=False)
        elif a == "add_reminder":
            text = str(d.get("text", "")).strip()[:60]
            mins = max(1, min(1440, int(d.get("minutes", 10))))
            if text:
                c["custom_reminders"].append([time.time() + mins * 60, text])
                c["custom_reminders"].sort()
        elif a == "del_reminder":
            i = int(d.get("i", -1))
            if 0 <= i < len(c["custom_reminders"]):
                c["custom_reminders"].pop(i)
        elif a == "launch_open":
            i = int(d.get("i", -1))
            if 0 <= i < len(c["launch"]):
                try:
                    W.open_target(c["launch"][i]["target"])
                except Exception:
                    return {"error": "open failed"}
        elif a == "launch_pick":
            return {"path": self.pick_path(d.get("kind") == "folder")}
        elif a == "launch_add":
            name, target = str(d.get("name", "")).strip()[:30], str(d.get("target", "")).strip()
            if name and target:
                c["launch"].append({"name": name, "target": target})
        elif a == "launch_del":
            i = int(d.get("i", -1))
            if 0 <= i < len(c["launch"]):
                c["launch"].pop(i)
        elif a == "launch_move":
            i, j = int(d.get("i", -1)), int(d.get("i", -1)) + int(d.get("dir", 0))
            L = c["launch"]
            if 0 <= i < len(L) and 0 <= j < len(L):
                L[i], L[j] = L[j], L[i]
        elif a == "tool":
            self.run_tool(d.get("name"))
        elif a == "notes":
            with open(NOTES_PATH, "w", encoding="utf-8") as f:
                f.write(str(d.get("text", "")))
        elif a == "pet":
            op = d.get("op")
            if op == "feed":
                self.feed(d.get("food"))
            elif op == "pat":
                self.pat()
            elif op == "sleep":
                self.toggle_sleep()
            elif op in ACT.ACTIONS:
                self.start_action(op)
        elif a == "character":
            cid = str(d.get("id", ""))
            if self.pet_image(cid) is not None:
                c["character"] = cid
                self.load_pet()
                self.jump()
                self.burst("star", 4)
        elif a == "wear":
            oid = str(d.get("id", ""))
            cur = c["character"]
            if not oid:
                c["wearing"].pop(cur, None)
            elif any(o["id"] == oid and o["pet"] == cur for o in c["outfits"]):
                c["wearing"][cur] = oid
            self.load_pet()
            self.burst("sparkle", 4)
        elif a == "import_pet":
            img = self.save_upload(d.get("png"))
            if img is None:
                return {"error": "bad image"}
            os.makedirs(CUSTOM_DIR, exist_ok=True)
            cid = "c_%d" % int(time.time() * 1000)
            img.save(os.path.join(CUSTOM_DIR, cid + ".png"))
            name = (str(d.get("name", "")).strip() or "My pet")[:16]
            if d.get("mode") == "outfit":
                cur = c["character"]
                c["outfits"].append({"id": cid, "pet": cur, "name": name, "file": cid + ".png"})
                c["wearing"][cur] = cid
            else:
                c["custom_pets"].append({"id": cid, "name": name, "file": cid + ".png"})
                c["character"] = cid
            self.load_pet()
            self.jump()
            self.burst("star", 5)
            self.save()
            return {"ok": True, "id": cid}
        elif a in ("delete_pet", "delete_outfit"):
            cid = str(d.get("id", ""))
            lst = c["custom_pets"] if a == "delete_pet" else c["outfits"]
            for p in list(lst):
                if p["id"] == cid:
                    lst.remove(p)
                    try:
                        os.remove(os.path.join(CUSTOM_DIR, p["file"]))
                    except OSError:
                        pass
            for pet, oid in list(c["wearing"].items()):
                if oid == cid or pet == cid:
                    c["wearing"].pop(pet, None)
            if c["character"] == cid:
                c["character"] = "p01"
            self.load_pet()
        elif a == "avatar":
            mode = str(d.get("mode", ""))
            if mode == "custom":
                img = self.save_upload(d.get("png"), 400)
                if img is None:
                    return {"error": "bad image"}
                img.save(AVATAR_PATH)
                c["avatar"] = "custom"
            elif mode == "" or re.fullmatch(r"(p\d+|c_\d+)", mode):
                c["avatar"] = mode
        elif a == "lines":
            c["lines"] = [str(x).strip()[:60] for x in d.get("lines", []) if str(x).strip()][:50]
        elif a.startswith("chat_"):
            return self.chat_action(a, d)
        elif a == "autostart":
            W.set_startup(bool(d.get("on")), APP_DIR, MAIN_SCRIPT, FROZEN)
        elif a == "quit":
            self.root.after(300, self.quit)
        self.save()
        return {"ok": True}

    def chat_action(self, a, d):
        ch = self.chat
        try:
            if a == "chat_config":
                server = str(d.get("server", "")).strip().rstrip("/")
                if server and not server.startswith("http"):
                    server = "https://" + server
                key = str(d.get("key", "")).strip()
                name = str(d.get("name", "")).strip()[:20]
                if not server or not name:
                    return {"error": "need server and name"}
                ch.test_server(server, key)
                changed = (server, key) != (ch.server, ch.key)
                ch.c.update(server=server, key=key)
                ch.rename(name)
                if changed:
                    ch.stop_all()
                    ch.start()
                elif not ch.conns:
                    ch.start()
            elif a == "chat_create":
                code = ch.create(str(d.get("title", "")), "pair" if d.get("kind") == "pair" else "group")
                self.save()
                return {"ok": True, "code": code}
            elif a == "chat_join":
                code = ch.join(str(d.get("code", "")), str(d.get("title", "")))
                if not code:
                    return {"error": "bad code"}
                self.save()
                return {"ok": True, "code": code}
            elif a == "chat_leave":
                ch.leave(str(d.get("room", "")))
            elif a == "chat_rename_room":
                r = ch.room(str(d.get("room", "")))
                if r:
                    r["title"] = str(d.get("title", "")).strip()[:20] or r["title"]
            elif a == "chat_read":
                ch.mark_read(str(d.get("room", "")))
            elif a == "chat_autoplay":
                ch.c["autoplay"] = bool(d.get("on"))
            elif a == "chat_send":
                kind = str(d.get("kind", ""))
                room = str(d.get("room", ""))
                if kind in ("voice", "image"):
                    ch.send(room, kind, data=str(d.get("data", "")), mime=str(d.get("mime", "")),
                            dur=float(d.get("dur", 0) or 0))
                else:
                    ch.send(room, kind, text=str(d.get("text", ""))[:2000])
            elif a == "chat_play":
                path = ch.fetch_media(str(d.get("room", "")), int(d.get("id", 0)), "audio/wav")
                W.play_wav(path)
        except Exception as e:
            return {"error": str(e)[:160] or "error"}
        self.save()
        return {"ok": True}

    def chat_messages(self, room, after):
        return {"msgs": self.chat.messages(room, after), "uid": self.chat.uid}

    def chat_media(self, room, mid):
        for m in self.chat.messages(room):
            if m["id"] == mid:
                path = self.chat.fetch_media(room, mid, m.get("mime"))
                with open(path, "rb") as f:
                    return f.read(), m.get("mime") or "application/octet-stream"
        return None, None

    def pick_path(self, folder):
        tmp = tk.Toplevel(self.root)
        tmp.withdraw()
        tmp.attributes("-topmost", True)
        try:
            p = filedialog.askdirectory(parent=tmp) if folder else filedialog.askopenfilename(parent=tmp)
        finally:
            tmp.destroy()
        return os.path.normpath(p) if p else ""

    def run_tool(self, name):
        tools = {
            "lock": W.lock_screen,
            "screenshot": lambda: W.open_target("ms-screenclip:"),
            "desktop": lambda: W.press_keys("win", "d"),
            "calc": lambda: W.open_target("calc.exe"),
            "taskmgr": lambda: W.open_target("taskmgr.exe"),
            "downloads": lambda: W.open_target(os.path.join(os.path.expanduser("~"), "Downloads")),
            "notepad": lambda: W.open_target("notepad.exe"),
            "recycle": W.empty_recycle_bin,
            "folder": lambda: W.open_target(APP_DIR),
        }
        fn = tools.get(name)
        if fn:
            try:
                fn()
            except Exception:
                log_error()

    # ---------------------------------------------------------- save / quit
    def save(self):
        self.cfg["pos"] = [int(self.fx), int(self.fy)]
        self.last_save = time.time()
        try:
            tmp = CONFIG_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=1)
            os.replace(tmp, CONFIG_PATH)
        except Exception:
            log_error()

    def quit(self):
        self.save()
        self.panel_close = True
        self.root.after(1200, self._really_quit)

    def _really_quit(self):
        self.chat.save()
        self.chat.stop_all()
        self.server.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    sys.excepthook = log_error
    try:
        PetApp().run()
    except Exception:
        log_error()
        raise
