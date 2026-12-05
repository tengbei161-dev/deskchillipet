# -*- coding: utf-8 -*-
"""All drawing (Pillow). Uses the hand-drawn elements in assets/ — nothing is drawn from plain shapes
except text bubbles and tiny particles."""
import os
import math
import random
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops, ImageOps

INK = (92, 70, 58, 255)          # warm brown, matches the crayon outlines
CREAM = (255, 251, 243, 250)


# ------------------------------------------------------------------ basics
def premul_bgra(img):
    r, g, b, a = img.split()
    r, g, b = (ImageChops.multiply(ch, a) for ch in (r, g, b))
    return Image.merge("RGBA", (b, g, r, a)).tobytes()


_fonts = {}


def font(size, bold=False):
    key = (int(size), bold)
    if key in _fonts:
        return _fonts[key]
    names = (["msyhbd.ttc", "msyh.ttc"] if bold else ["msyh.ttc"]) + ["segoeui.ttf", "arial.ttf"]
    windir = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
    cands = [os.path.join(windir, n) for n in names]
    cands += ["/usr/share/fonts/opentype/noto/NotoSansCJK-%s.ttc" % ("Bold" if bold else "Regular")]
    f = None
    for c in cands:
        if os.path.exists(c):
            try:
                f = ImageFont.truetype(c, int(size))
                break
            except Exception:
                pass
    _fonts[key] = f or ImageFont.load_default()
    return _fonts[key]


def wrap(text, fnt, maxw):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for ch in para:
            if fnt.getlength(cur + ch) > maxw and cur:
                if ch != " " and " " in cur and ord(ch) < 0x2E80:
                    head, _, tail = cur.rpartition(" ")
                    lines.append(head)
                    cur = tail + ch
                else:
                    lines.append(cur.rstrip())
                    cur = ch.lstrip()
            else:
                cur += ch
        lines.append(cur)
    return lines


def fit_h(img, h):
    h = max(1, int(h))
    return img.resize((max(1, int(img.width * h / img.height)), h), Image.LANCZOS)


def fit_w(img, w):
    w = max(1, int(w))
    return img.resize((w, max(1, int(img.height * w / img.width))), Image.LANCZOS)


def fade(img, a):
    if a >= 0.999:
        return img
    im = img.copy()
    im.putalpha(im.split()[3].point(lambda v: int(v * max(0.0, a))))
    return im


def square_thumb(img, size, pad=0.08):
    bb = img.getbbox()
    if bb:
        img = img.crop(bb)
    inner = int(size * (1 - 2 * pad))
    im = img.copy()
    im.thumbnail((inner, inner), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
    return out


class Assets:
    def __init__(self, folder):
        self.folder = folder
        self.cache = {}

    def get(self, name):
        if name not in self.cache:
            p = os.path.join(self.folder, name + ".png")
            self.cache[name] = Image.open(p).convert("RGBA") if os.path.exists(p) else None
        return self.cache[name]

    def h(self, name, height, flip=False):
        key = (name, int(height), flip)
        if key not in self.cache:
            im = self.get(name)
            if im is None:
                return None
            im = fit_h(im, height)
            self.cache[key] = ImageOps.mirror(im) if flip else im
        return self.cache[key]


def _smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def default_rig(w, h):
    return {"neck": [w * 0.5, h * 0.62], "tail": None, "paws": [[w * 0.33, h * 0.95], [w * 0.62, h * 0.95]]}


def puppet(img, rig, tail=0.0, paw0=0.0, paw1=0.0, head=0.0, head_dy=0.0):
    """Puppet-warp ONE flat picture: bend the head, each front paw and the tail on their own,
    while the rest of the body stays put (like Photoshop's Puppet Warp). rig is in img pixels."""
    w, h = img.size
    pad = int(h * 0.12)
    W, H = w + 2 * pad, h + pad
    src = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    src.alpha_composite(img, (pad, pad))
    nx, ny = rig["neck"][0] + pad, rig["neck"][1] + pad
    hr = math.radians(head)
    tb = te = None
    if rig.get("tail") and abs(tail) > 0.1:
        tb = (rig["tail"][0][0] + pad, rig["tail"][0][1] + pad)
        te = (rig["tail"][1][0] + pad, rig["tail"][1][1] + pad)
        tl = math.hypot(te[0] - tb[0], te[1] - tb[1]) or 1
        tu = ((te[0] - tb[0]) / tl, (te[1] - tb[1]) / tl)
        tr = math.radians(tail)
    paws = [((p[0] + pad, p[1] + pad), lift) for p, lift in zip(rig.get("paws") or [], (paw0, paw1)) if lift]
    sig = w * 0.09

    def disp(x, y):
        dx = dy = 0.0
        if (abs(head) > 0.1 or head_dy) and y < ny:
            wgt = _smooth((ny - y) / (h * 0.30))
            a = hr * wgt
            rx, ry = x - nx, y - ny
            dx += rx * math.cos(a) - ry * math.sin(a) - rx
            dy += rx * math.sin(a) + ry * math.cos(a) - ry + head_dy * wgt
        if tb:
            rx, ry = x - tb[0], y - tb[1]
            along = (rx * tu[0] + ry * tu[1]) / tl
            perp = abs(-rx * tu[1] + ry * tu[0]) / tl
            if along > -0.15:
                wgt = _smooth(along / 0.9 + 0.15) * max(0.0, 1 - max(0.0, perp - 0.35) / 0.5)
                a = tr * wgt
                dx += rx * math.cos(a) - ry * math.sin(a) - rx
                dy += rx * math.sin(a) + ry * math.cos(a) - ry
        for (px, py), lift in paws:
            if y > ny:
                d2 = (x - px) ** 2 + (y - py) ** 2
                dy -= lift * math.exp(-d2 / (2 * sig * sig))
        return dx, dy

    step = max(3, w // 22)
    xs = list(range(0, W, step)) + ([W] if (W - 1) % step else [])
    ys = list(range(0, H, step)) + ([H] if (H - 1) % step else [])
    srcpt = {}
    for y in ys:
        for x in xs:
            dx, dy = disp(x, y)
            srcpt[(x, y)] = (x - dx, y - dy)
    mesh = []
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
            q = srcpt[(x0, y0)] + srcpt[(x0, y1)] + srcpt[(x1, y1)] + srcpt[(x1, y0)]
            mesh.append(((x0, y0, x1, y1), q))
    out = src.transform((W, H), Image.MESH, mesh, resample=Image.BICUBIC)
    return out.crop((0, 0, W, H)), pad      # feet line moved down by 0 (bottom unchanged); x offset = pad


def transform(img, sx=1.0, sy=1.0, rot=0.0, pivot="feet"):
    """Squash/stretch and tilt. Returns (image, feet_y) — feet_y is where the ground line is in the image."""
    w, h = img.size
    nw, nh = max(1, int(w * sx)), max(1, int(h * sy))
    im = img if (nw, nh) == (w, h) else img.resize((nw, nh), Image.BICUBIC)
    if abs(rot) < 0.3:
        return im, nh
    side = int(math.hypot(nw, nh)) * 2 + 4
    c = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    if pivot == "centre":
        c.alpha_composite(im, ((side - nw) // 2, (side - nh) // 2))
        c = c.rotate(rot, resample=Image.BICUBIC)
        feet = side // 2 + nh // 2
    else:
        c.alpha_composite(im, ((side - nw) // 2, side // 2 - nh))
        c = c.rotate(rot, resample=Image.BICUBIC, center=(side / 2, side / 2))
        feet = side // 2
    bb = c.getbbox()
    if not bb:
        return im, nh
    l, t, r, b = bb
    l = min(l, side // 2 - 1)
    r = max(r, side // 2 + 1)
    w2 = max(side // 2 - l, r - side // 2)
    c = c.crop((side // 2 - w2, t, side // 2 + w2, max(b, feet)))
    return c, feet - t


# ------------------------------------------------------------------ speech bubble & bits
def bubble(text, maxw, scale=1.0, image=None):
    f = font(12.5 * scale)
    px, py = int(11 * scale), int(7 * scale)
    lines = wrap(text, f, maxw - 2 * px)[:4] if text else []
    lh = int(f.size * 1.35)
    pic = None
    if image is not None:
        pic = image.copy()
        pic.thumbnail((int(maxw - 2 * px), int(110 * scale)), Image.LANCZOS)
    tw = int(max([f.getlength(l) for l in lines] + [pic.width if pic else 0, 10]))
    gap = int(5 * scale) if (pic and lines) else 0
    w = tw + 2 * px
    h = lh * len(lines) + (pic.height if pic else 0) + gap + 2 * py
    tail = int(7 * scale)
    S = 3
    im = Image.new("RGBA", ((w + 8) * S, (h + tail + 8) * S), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([4 * S, 6 * S, (w + 4) * S, (h + 6) * S], radius=int(13 * S * scale),
                                         fill=(90, 60, 40, 50))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3 * S)))
    d = ImageDraw.Draw(im)
    box = [4 * S, 3 * S, (w + 4) * S, (h + 3) * S]
    lw = int(1.8 * S * scale)
    d.rounded_rectangle(box, radius=int(13 * S * scale), fill=CREAM, outline=(138, 106, 85, 255), width=lw)
    cx = (w + 8) * S // 2
    tri = [(cx - 6 * S * scale, (h + 3) * S - lw), (cx + 6 * S * scale, (h + 3) * S - lw), (cx, (h + 3 + tail) * S)]
    d.polygon(tri, fill=CREAM)
    d.line([tri[0], tri[2], tri[1]], fill=(138, 106, 85, 255), width=lw, joint="curve")
    im = im.resize((w + 8, h + tail + 8), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    y = 3 + py
    if pic:
        im.alpha_composite(pic, ((w + 8 - pic.width) // 2, y))
        y += pic.height + gap
    for i, l in enumerate(lines):
        d.text(((w + 8 - f.getlength(l)) / 2, y + i * lh), l, font=f, fill=INK)
    return im


def pill(text, color, scale=1.0):
    f = font(11 * scale, bold=True)
    tw = int(f.getlength(text))
    w, h = tw + int(16 * scale), int(f.size * 1.55)
    S = 3
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=h * S // 2, fill=color,
                                         outline=(255, 255, 255, 230), width=int(1.5 * S))
    im = im.resize((w, h), Image.LANCZOS)
    ImageDraw.Draw(im).text(((w - tw) / 2, (h - f.size) / 2 - scale), text, font=f, fill=(255, 255, 255, 255))
    return im


def dot(size, color):
    S = 4
    im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([0, 0, size * S - 1, size * S - 1], fill=color)
    return im.resize((size, size), Image.LANCZOS)


def note(size, color=(214, 120, 120)):
    im = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((0, 0), "♪", font=font(size * 1.4, True), fill=color + (255,))
    return im.crop(im.getbbox() or (0, 0, 1, 1))


def zzz(size):
    im = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((2, 0), "z", font=font(size, True), fill=(140, 150, 205, 255))
    return im


# ------------------------------------------------------------------ winter decorations (from assets)
def snow_strip(assets, width, height, seed=1, holly=False):
    """A row of the drawn snow piles, overlapping, to lie on a window top or above the taskbar.
    Bottom of the image = the surface the snow rests on."""
    rnd = random.Random(seed * 7919 + width)
    out = Image.new("RGBA", (width, int(height * 1.15)), (0, 0, 0, 0))
    base = out.height
    pieces = []
    x = 0
    while True:
        name = "snowpile" if rnd.random() < 0.72 else "cloud"
        hh = height * (rnd.uniform(0.8, 1.0) if name == "snowpile" else rnd.uniform(0.6, 0.75))
        im = assets.h(name, hh, flip=rnd.random() < 0.5)
        if im is None or x + im.width > width:
            break
        pieces.append((im, x))
        x += int(im.width * rnd.uniform(0.45, 0.58))
    if pieces:                                       # centre the row on the surface
        last_im, last_x = pieces[-1]
        shift = (width - (last_x + last_im.width)) // 2
        for i in list(range(0, len(pieces), 2)) + list(range(1, len(pieces), 2)):
            im, px = pieces[i]
            out.alpha_composite(im, (px + shift, base - im.height))
    if holly:
        h = assets.h("holly", height * 0.95)
        if h is not None:
            out.alpha_composite(h, (int(height * 0.15), max(0, base - h.height - int(height * 0.25))))
    return out


def ground_scene(assets, unit):
    """Little winter corner: tree, fence, bush, gift, candy cane — sitting on the snow."""
    parts = [("tree", 1.0, 0), ("fence", 0.52, -0.12), ("bush", 0.42, -0.18), ("gift", 0.40, -0.06),
             ("candy", 0.44, -0.04)]
    ims = [(assets.h(n, unit * s), off) for n, s, off in parts]
    ims = [(im, off) for im, off in ims if im is not None]
    if not ims:
        return None
    W = sum(int(im.width * (1 + off)) for im, off in ims) + int(unit * 0.3)
    H = max(im.height for im, _ in ims)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    x = 0
    for im, off in ims:
        out.alpha_composite(im, (x, H - im.height))
        x += int(im.width * (1 + off))
    return out


def twinkle_frames(img, n=16):
    frames = []
    for i in range(n):
        p = math.sin(math.pi * i / (n - 1))
        s = max(1, int(img.width * (0.45 + 0.55 * p)))
        st = fade(fit_w(img, s), p)
        c = Image.new("RGBA", img.size, (0, 0, 0, 0))
        c.alpha_composite(st, ((img.width - st.width) // 2, (img.height - st.height) // 2))
        frames.append(c)
    return frames


def spin_frames(img, n=12):
    side = int(max(img.size) * 1.42) + 2
    base = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    base.alpha_composite(img, ((side - img.width) // 2, (side - img.height) // 2))
    return [base.rotate(360 * i / n, resample=Image.BICUBIC) for i in range(n)]


def header_frame(frame, width):
    """Shorten the drawn wooden sign so it fits as the panel header (cut a band out of the middle)."""
    w, h = frame.size
    top = frame.crop((0, 0, w, int(h * 0.34)))
    bot = frame.crop((0, int(h * 0.58), w, h))
    out = Image.new("RGBA", (w, top.height + bot.height), (0, 0, 0, 0))
    out.alpha_composite(top, (0, 0))
    out.alpha_composite(bot, (0, top.height))
    return fit_w(out, width)
