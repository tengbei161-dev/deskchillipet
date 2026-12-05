# -*- coding: utf-8 -*-
"""Things the pet can do. Each action moves the pet (squash / tilt / hop / walk) and uses the
hand-drawn props from assets/ (gingerbread, candy cane, bell, snowflake, gift, cloud...)."""
import math
import random
import time

from . import art


def ease(p):
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


class Prop:
    """A small picture standing on the same surface as the pet (its own see-through window)."""

    def __init__(self, app, name, height, x, y):
        self.app = app
        self.surface = app.make_surface(clickthrough=True)
        self.base = app.assets.h(name, height)
        self.frames = None
        self.img = self.base
        self.x, self.y = x, y            # bottom-centre on screen
        self.vx = self.vy = 0.0
        self.alpha = 1.0
        self.rot_i = 0
        self.crop = 1.0                  # how much is left (for food being eaten)
        self.crop_side = 1
        self.dirty = True

    def spin(self):
        if self.frames is None:
            self.frames = art.spin_frames(self.base, 12)
        self.rot_i = (self.rot_i + (1 if self.vx >= 0 else -1)) % 12
        self.img = self.frames[self.rot_i]
        self.dirty = True

    def draw(self):
        if self.base is None:
            return
        img = self.img
        if self.crop < 0.999:
            w = max(1, int(img.width * self.crop))
            img = img.crop((0, 0, w, img.height)) if self.crop_side > 0 else img.crop((img.width - w, 0, img.width, img.height))
        if self.alpha < 0.999:
            img = art.fade(img, self.alpha)
        if self.dirty or self.alpha < 0.999 or self.crop < 0.999:
            self.surface.show(img, self.x - img.width / 2, self.y - img.height)
            self.dirty = False
        else:
            self.surface.move(self.x - img.width / 2, self.y - img.height)
        self.app.pet.top()

    def remove(self):
        self.surface.hide()
        self.app.free_surface(self.surface)


class Action:
    name = "base"
    walking = False

    def __init__(self, app):
        self.app = app
        self.t0 = time.time()
        self.props = []

    def t(self):
        return time.time() - self.t0

    def prop(self, name, height_units, x, y):
        p = Prop(self.app, name, height_units * self.app.k, x, y)
        self.props.append(p)
        return p

    def finish(self):
        for p in self.props:
            p.remove()
        self.props = []

    def step(self, now):           # return a pose dict, or None when finished
        return None


def clamp_x(app, x):
    lo, hi = app.support_bounds()
    m = 26 * app.k
    return min(max(x, lo + m), hi - m)


# ------------------------------------------------------------------ eating
class Eat(Action):
    name = "eat"

    def __init__(self, app, food=None):
        super().__init__(app)
        self.food_name = food or random.choice(["gingerbread", "candy"])
        k = app.k
        x = clamp_x(app, app.fx + app.facing * 34 * k)
        if abs(x - app.fx) < 20 * k:                   # no room on that side: turn round
            app.facing *= -1
            x = clamp_x(app, app.fx + app.facing * 34 * k)
        self.food = self.prop(self.food_name, 24 if self.food_name == "gingerbread" else 26, x, app.fy)
        self.food.crop_side = 1 if app.facing < 0 else -1      # the side near the pet disappears first
        self.bites = 0
        app.say(app.t("yum_start"), 2)

    def step(self, now):
        t = self.t()
        a = self.app
        if t < 0.5:                                    # food drops in
            self.food.y = a.fy - (1 - ease(t / 0.5)) * 40 * a.k
            self.food.draw()
            return {"sx": 1, "sy": 1.03, "rot": 0, "dy": 0}
        cycle = (t - 0.5) % 0.7
        bite_now = int((t - 0.5) / 0.7)
        if bite_now > self.bites and self.bites < 4:
            self.bites = bite_now
            self.food.crop = max(0.0, 1 - self.bites * 0.25)
            a.burst("crumb", 3, side=a.facing)
        lean = math.sin(math.pi * min(1, cycle / 0.45)) if cycle < 0.45 else 0
        self.food.y = a.fy
        if self.food.crop > 0:
            self.food.draw()
        else:
            self.food.surface.hide()
        if self.bites >= 4 and t > 0.5 + 0.7 * 4 + 0.3:
            a.fed()
            return None
        return {"sx": 1 + 0.04 * lean, "sy": 1 - 0.06 * lean, "rot": -a.facing * 10 * lean, "dy": 0}


# ------------------------------------------------------------------ chasing a toy
class Toy(Action):
    name = "toy"
    walking = True

    def __init__(self, app, toy=None):
        super().__init__(app)
        k = app.k
        self.toy = self.prop(toy or random.choice(["bell", "star"]), 20,
                             clamp_x(app, app.fx + app.facing * 110 * k), app.fy)
        self.toy.y = app.fy - 60 * k
        self.toy.vy = 0
        self.pounces = 0
        self.phase = "drop"
        self.jump_t = 0

    def physics(self):
        a = self.app
        p = self.toy
        lo, hi = a.support_bounds()
        p.vy += 0.9 * a.k
        p.x += p.vx
        p.y += p.vy
        if p.x < lo + 12 * a.k or p.x > hi - 12 * a.k:
            p.vx = -p.vx * 0.7
            p.x = min(max(p.x, lo + 12 * a.k), hi - 12 * a.k)
        if p.y >= a.fy:
            p.y = a.fy
            p.vy = -p.vy * 0.45 if abs(p.vy) > 2 * a.k else 0
            p.vx *= 0.86
        if abs(p.vx) > 0.4:
            p.spin()
        p.dirty = True
        p.draw()

    def step(self, now):
        a = self.app
        k = a.k
        self.physics()
        t = self.t()
        if self.phase == "drop":
            if t > 0.6:
                self.phase = "walk"
            return {"sx": 1, "sy": 1, "rot": 0, "dy": 0, "look": 1}
        if self.phase == "walk":
            d = self.toy.x - a.fx
            a.facing = 1 if d > 0 else -1
            if abs(d) < 30 * k and abs(self.toy.vx) < 1:
                self.phase = "pounce"
                self.jump_t = t
            else:
                a.fx += a.facing * 2.4 * k
                ph = t * 11
                return {"sx": 1, "sy": 1 - 0.03 * math.cos(2 * ph), "rot": math.sin(ph) * 5,
                        "dy": -abs(math.sin(ph)) * 4 * k, "walk": True}
            if t > 12:
                self.phase = "done"
        if self.phase == "pounce":
            p = (t - self.jump_t) / 0.45
            if p >= 1:
                self.pounces += 1
                self.toy.vx = a.facing * random.uniform(5, 8) * k
                self.toy.vy = -random.uniform(5, 8) * k
                a.burst("sparkle", 2)
                if self.pounces >= 3:
                    self.phase = "done"
                    self.done_t = t
                    a.happy(1.5)
                else:
                    self.phase = "walk"
                return {"sx": 1.08, "sy": 0.92, "rot": 0, "dy": 0}
            return {"sx": 1 - 0.05 * math.sin(math.pi * p), "sy": 1 + 0.08 * math.sin(math.pi * p),
                    "rot": -a.facing * 12 * math.sin(math.pi * p), "dy": -math.sin(math.pi * p) * 22 * k}
        if self.phase == "done":
            fade_p = (t - getattr(self, "done_t", t)) / 1.2
            self.toy.alpha = max(0, 1 - fade_p)
            if fade_p >= 1:
                return None
            return {"sx": 1, "sy": 1, "rot": 0, "dy": 0}
        return {"sx": 1, "sy": 1, "rot": 0, "dy": 0}


# ------------------------------------------------------------------ catching a snowflake
class Snowflake(Action):
    name = "snowflake"

    def __init__(self, app):
        super().__init__(app)
        k = app.k
        self.flake = self.prop("snowflake", 18, app.fx + random.uniform(-50, 50) * k, app.fy - 230 * k)
        self.caught = None

    def step(self, now):
        a = self.app
        k = a.k
        t = self.t()
        f = self.flake
        if self.caught is None:
            f.y += 1.3 * k
            f.x += math.sin(t * 2.2) * 0.9 * k
            if int(t * 10) % 2 == 0:
                f.spin()
            f.draw()
            d = f.x - a.fx
            a.facing = 1 if d > 0 else -1
            if abs(d) > 8 * k:
                a.fx += max(-1.6 * k, min(1.6 * k, d * 0.06))
            head = a.fy - a.pet_h * 0.9
            if f.y > head - 34 * k:
                self.caught = t
                f.surface.hide()
                a.burst("sparkle", 5)
                a.happy(1.6)
            return {"sx": 0.98, "sy": 1.05, "rot": a.facing * 6, "dy": 0, "look_up": True}
        p = (t - self.caught) / 0.5
        if p >= 1:
            a.say(a.t("caught"), 2)
            return None
        return {"sx": 0.95, "sy": 1.08, "rot": 0, "dy": -math.sin(math.pi * p) * 26 * k}


# ------------------------------------------------------------------ opening a present
class Gift(Action):
    name = "gift"

    def __init__(self, app):
        super().__init__(app)
        k = app.k
        x = clamp_x(app, app.fx + app.facing * 40 * k)
        self.gift = self.prop("gift", 26, x, app.fy - 140 * k)
        self.gift.vy = 0
        self.landed = None

    def step(self, now):
        a = self.app
        k = a.k
        t = self.t()
        g = self.gift
        if self.landed is None:
            g.vy += 1.0 * k
            g.y += g.vy
            if g.y >= a.fy:
                g.y = a.fy
                if abs(g.vy) > 3 * k:
                    g.vy = -g.vy * 0.35
                else:
                    self.landed = t
            g.dirty = True
            g.draw()
            return {"sx": 1, "sy": 1.04, "rot": 0, "dy": 0}
        s = t - self.landed
        if s < 2.4:                                   # nudge it three times, it wiggles
            cyc = s % 0.8
            nudge = math.sin(math.pi * min(1, cyc / 0.4)) if cyc < 0.4 else 0
            g.img = g.base.rotate(math.sin(s * 25) * 8 * nudge, resample=3, expand=True)
            g.dirty = True
            g.draw()
            return {"sx": 1 + 0.04 * nudge, "sy": 1 - 0.05 * nudge, "rot": -a.facing * 9 * nudge, "dy": 0}
        if s < 2.5:
            g.surface.hide()
            a.burst("star", 4, at=(g.x - a.fx, -10 * k))
            a.burst("heart", 3, at=(g.x - a.fx, -6 * k))
            a.cfg["mood"] = min(100, a.cfg["mood"] + 10)
            a.say(a.t("gift"), 2.5)
        if s > 3.3:
            return None
        p = (s - 2.5) / 0.8
        return {"sx": 1, "sy": 1.04, "rot": 0, "dy": -abs(math.sin(math.pi * p * 2)) * 14 * k}


# ------------------------------------------------------------------ simple moves (no props)
class Roll(Action):
    name = "roll"

    def step(self, now):
        a = self.app
        p = self.t() / 1.3
        if p >= 1:
            return None
        lo, hi = a.support_bounds()
        nx = a.fx + a.facing * 1.8 * a.k
        if lo + 26 * a.k < nx < hi - 26 * a.k:
            a.fx = nx
        return {"sx": 1, "sy": 1, "rot": -a.facing * 360 * ease(p), "dy": -math.sin(math.pi * p) * 10 * a.k,
                "pivot": "centre"}


class Stretch(Action):
    name = "stretch"

    def step(self, now):
        t = self.t()
        if t < 0.7:
            p = ease(t / 0.7)
        elif t < 1.5:
            p = 1
        elif t < 2.1:
            p = 1 - ease((t - 1.5) / 0.6)
        else:
            return None
        wob = math.sin(t * 30) * 0.015 if 0.7 < t < 1.5 else 0
        return {"sx": 1 + 0.24 * p + wob, "sy": 1 - 0.18 * p, "rot": 0, "dy": 0}


class Dance(Action):
    name = "dance"

    def __init__(self, app):
        super().__init__(app)
        self.flip = 0

    def step(self, now):
        a = self.app
        t = self.t()
        if t > 3.2:
            return None
        n = int(t / 0.4)
        if n != self.flip:
            self.flip = n
            a.facing *= -1
            if n % 2:
                a.burst("note", 1)
        ph = t * math.pi / 0.4
        return {"sx": 1, "sy": 1 + 0.04 * math.sin(ph * 2), "rot": math.sin(ph) * 9,
                "dy": -abs(math.sin(ph)) * 9 * a.k}


class SnowPlay(Action):
    name = "snow"

    def step(self, now):
        a = self.app
        t = self.t()
        if t > 2.8:
            a.happy(1)
            return None
        if int(t * 12) % 2 == 0:
            a.burst("snow", 2, side=-a.facing)
        return {"sx": 1.05, "sy": 0.94, "rot": -a.facing * (8 + math.sin(t * 28) * 6), "dy": -abs(math.sin(t * 14)) * 3 * a.k}


class LookAround(Action):
    name = "look"

    def __init__(self, app):
        super().__init__(app)
        self.n = 0

    def step(self, now):
        a = self.app
        t = self.t()
        if t > 3.0:
            return None
        n = int(t / 0.9)
        if n != self.n:
            self.n = n
            a.facing *= -1
        tilt = math.sin(min(1, (t % 0.9) / 0.3) * math.pi / 2)
        return {"sx": 1, "sy": 1, "rot": a.facing * 6 * tilt, "dy": 0}


class Mail(Action):
    """A message arrived: a little bell rings above the pet's head and it looks up happily."""
    name = "mail"

    def __init__(self, app):
        super().__init__(app)
        k = app.k
        self.bell = self.prop("bell", 22, app.fx, app.fy - app.pet_h - 30 * k)

    def step(self, now):
        a = self.app
        t = self.t()
        b = self.bell
        if t > 1.8:
            return None
        drop = min(1.0, t / 0.35)
        b.y = a.fy - a.pet_h - 26 * a.k - (1 - ease(drop)) * 30 * a.k
        b.img = b.base.rotate(math.sin(t * 30) * 18 * (1 - t / 1.8), resample=3, expand=True)
        b.alpha = 1 if t < 1.4 else max(0, (1.8 - t) / 0.4)
        b.dirty = True
        b.draw()
        return {"sx": 0.97, "sy": 1.05, "rot": 0, "dy": -abs(math.sin(t * 9)) * 5 * a.k}


class Poked(Action):
    """Somebody poked you: the pet jumps and wiggles."""
    name = "poked"

    def step(self, now):
        a = self.app
        t = self.t()
        if t > 1.4:
            return None
        hop = abs(math.sin(t * math.pi / 0.35)) if t < 0.7 else 0
        return {"sx": 1 + 0.05 * hop, "sy": 1 - 0.04 * hop, "rot": math.sin(t * 34) * 10 * (1 - t / 1.4),
                "dy": -hop * 16 * a.k}


ACTIONS = {"mail": Mail, "poked": Poked, "eat": Eat, "toy": Toy, "snowflake": Snowflake, "gift": Gift, "roll": Roll,
           "stretch": Stretch, "dance": Dance, "snow": SnowPlay, "look": LookAround}
IDLE_WEIGHTS = [("look", 12), ("stretch", 10), ("snow", 9), ("toy", 10), ("snowflake", 8),
                ("dance", 6), ("roll", 6), ("gift", 3), ("eat", 4)]


def pick_idle():
    total = sum(w for _, w in IDLE_WEIGHTS)
    r = random.uniform(0, total)
    for name, w in IDLE_WEIGHTS:
        r -= w
        if r <= 0:
            return name
    return "look"
