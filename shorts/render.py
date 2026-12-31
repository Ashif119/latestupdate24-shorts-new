"""Frame renderer (Pillow) + ffmpeg encoder. One encoded mp4 per scene, joined with the
concat demuxer (no re-encode), audio added last with the video stream copied."""
from __future__ import annotations

import hashlib
import math
import os
import re
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import ASSETS, FPS, H, SITE_URL, W

FONT_B = str(ASSETS / "fonts" / "Inter-Bold.otf")
FONT_X = str(ASSETS / "fonts" / "InterDisplay-Bold.otf")
WHITE = (255, 255, 255)

THEMES = [
    dict(name="navy", tint=(8, 20, 48), a1=(255, 196, 0), a2=(255, 122, 26), good=(46, 204, 113), soft=(190, 205, 230)),
    dict(name="forest", tint=(6, 38, 28), a1=(255, 214, 10), a2=(255, 140, 0), good=(80, 220, 140), soft=(200, 225, 210)),
    dict(name="plum", tint=(34, 12, 56), a1=(255, 205, 64), a2=(255, 99, 132), good=(72, 219, 160), soft=(214, 200, 235)),
    dict(name="ember", tint=(40, 10, 16), a1=(255, 200, 60), a2=(255, 90, 60), good=(70, 210, 130), soft=(235, 205, 205)),
]


@lru_cache(maxsize=None)
def F(size: int, display: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_X if display else FONT_B, int(size))


def fit_size(s: str, size: int, maxw: int, display: bool = False, minsize: int = 26) -> int:
    while size > minsize and F(size, display).getlength(s) > maxw:
        size -= 2
    return size


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def rise(t: float, delay: float, dur: float = 0.5, dist: int = 50):
    p = ease((t - delay) / dur)
    return p, int((1 - p) * dist)


def indian(n: float) -> str:
    s = str(int(round(n)))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return f"{head},{tail}"


# ------------------------------------------------------------------ drawing helpers
def text(im, xy, s, size, fill=WHITE, anchor="mm", display=False, alpha=1.0, maxw=None):
    if alpha <= 0 or not s:
        return
    if maxw:
        size = fit_size(s, size, maxw, display)
    f = F(size, display)
    x, y = xy
    if alpha >= 1:
        ImageDraw.Draw(im).text((x, y), s, font=f, fill=fill, anchor=anchor)
        return
    l, t, r, b = f.getbbox(s, anchor=anchor)
    x0, y0, x1, y1 = int(x + l - 6), int(y + t - 6), int(x + r + 6), int(y + b + 6)
    ov = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    ImageDraw.Draw(ov).text((x - x0, y - y0), s, font=f, fill=tuple(fill) + (int(255 * alpha),), anchor=anchor)
    im.paste(ov, (x0, y0), ov)


def pill(im, box, fill, alpha=1.0, r=36):
    if alpha <= 0:
        return
    x0, y0, x1, y1 = [int(v) for v in box]
    ov = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    ImageDraw.Draw(ov).rounded_rectangle((0, 0, x1 - x0 - 1, y1 - y0 - 1), r, fill=tuple(fill) + (int(255 * alpha),))
    im.paste(ov, (x0, y0), ov)


def dot(im, cx, cy, r, fill, alpha=1.0):
    if alpha <= 0:
        return
    ov = Image.new("RGBA", (2 * r + 2, 2 * r + 2), (0, 0, 0, 0))
    ImageDraw.Draw(ov).ellipse((1, 1, 2 * r + 1, 2 * r + 1), fill=tuple(fill) + (int(255 * alpha),))
    im.paste(ov, (int(cx - r - 1), int(cy - r - 1)), ov)


class Ctx:
    """Per-video state: theme (chosen from the article id so videos don't all look alike),
    background photo and cached derived images."""

    def __init__(self, article_id: str, image_path: Path | None):
        h = int(hashlib.sha1(article_id.encode()).hexdigest(), 16)
        self.theme = THEMES[h % len(THEMES)]
        self.ox = ((h >> 8) % 3 - 1) * 0.05
        self.logo = Image.open(ASSETS / "logo.png").convert("RGBA")
        self.photo = None
        if image_path and Path(image_path).exists():
            try:
                im = Image.open(image_path).convert("RGB")
                s = max(W / im.width, H / im.height)
                self.photo = im.resize((math.ceil(im.width * s), math.ceil(im.height * s)), Image.LANCZOS)
            except Exception as e:
                print(f"[render] background image unusable ({e}); using gradient")
        self._dark: dict = {}
        self._ramp = None

    def base(self, dark: float) -> Image.Image:
        key = round(dark, 2)
        if key not in self._dark:
            if self.photo is None:
                self._dark[key] = self._gradient()
            else:
                tint = Image.new("RGB", self.photo.size, self.theme["tint"])
                self._dark[key] = Image.blend(self.photo, tint, dark)
        return self._dark[key]

    def _gradient(self) -> Image.Image:
        tint = np.array(self.theme["tint"], dtype=np.float32)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        glow = np.exp(-(((xx - W * 0.7) / 700) ** 2 + ((yy - H * 0.25) / 800) ** 2))[..., None]
        top = np.clip(tint * 1.0 + glow * np.array(self.theme["a2"], dtype=np.float32) * 0.22, 0, 255)
        img = top * (1 - 0.35 * (yy / H))[..., None]
        return Image.fromarray(img.astype(np.uint8), "RGB")

    def rings(self) -> Image.Image:
        """Soft concentric rings that fill the empty upper half of a graphics-only hook."""
        if getattr(self, "_rings", None) is None:
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            for r, a in ((520, 28), (400, 40), (280, 56), (160, 80)):
                d.ellipse((W // 2 - r, 650 - r, W // 2 + r, 650 + r), outline=tuple(self.theme["a2"]) + (a,), width=10)
            self._rings = ov
        return self._rings

    def ramp(self) -> Image.Image:
        if self._ramp is None:
            a = np.zeros((H, 1), dtype=np.uint8)
            top, solid = H - 1300, H - 600
            for y in range(H):
                a[y, 0] = 0 if y < top else (int(235 * (y - top) / (solid - top)) if y < solid else 235)
            layer = Image.new("RGBA", (W, H), self.theme["tint"] + (0,))
            layer.putalpha(Image.fromarray(np.repeat(a, W, axis=1), "L"))
            self._ramp = layer
        return self._ramp


def bg(ctx: Ctx, zoom: float, dark: float) -> Image.Image:
    base = ctx.base(dark)
    bw, bh = base.size
    cw, ch = W / zoom, H / zoom
    cx = min(max(bw / 2 + ctx.ox * bw, cw / 2), bw - cw / 2)
    cy = bh / 2
    return base.resize((W, H), Image.BILINEAR, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))


def logo(im, ctx: Ctx, cx, cy, w, alpha=1.0):
    l = ctx.logo.resize((w, int(ctx.logo.height * w / ctx.logo.width)), Image.LANCZOS)
    if alpha < 1:
        l.putalpha(l.getchannel("A").point(lambda v: int(v * alpha)))
    im.paste(l, (cx - l.width // 2, cy - l.height // 2), l)


def tag(im, th, label):
    f = F(34)
    w = int(f.getlength(label)) + 60
    pill(im, (60, 110, 60 + w, 190), th["a1"])
    ImageDraw.Draw(im).text((90, 150), label, font=f, fill=th["tint"], anchor="lm")


def footer(im, ctx):
    logo(im, ctx, W // 2, 1858, 300)


# ------------------------------------------------------------------ scene templates
def design_dur(sc: dict) -> float:
    t = sc["template"]
    if t == "hook":
        return 4.0
    if t == "clip":
        return 4.0
    if t == "stat":
        return 5.0
    if t == "bars":
        return 0.5 + 0.7 * len(sc["bars"]) + 0.8 + 3.1
    if t == "checklist":
        return 0.6 + 0.9 * len(sc["items"]) + 0.2 + 1.8
    if t == "steps":
        return 0.5 + 0.85 * len(sc["steps"]) + 0.3 + 1.5
    if t == "facts":
        return 0.5 + 0.55 * len(sc["rows"]) + 0.6 + 1.5
    if t == "timeline":
        return 0.5 + 0.85 * len(sc["events"]) + 0.3 + 1.5
    return 4.5  # cta


def s_hook(ctx, d, t):
    th = ctx.theme
    im = bg(ctx, 1.0 + 0.06 * t / 4, 0.35)
    if ctx.photo is None:
        im.paste(ctx.rings(), (0, 0), ctx.rings())
    im.paste(ctx.ramp(), (0, 0), ctx.ramp())
    logo(im, ctx, W // 2, 170, 460, ease(t / 0.6))
    badge = str(d.get("badge", "")).strip().upper()[:16]
    if badge:  # CONFIRMED / OFFICIAL (green) or RUMOUR / UNCONFIRMED (orange): never present a rumour as fact
        p, _ = rise(t, 0.0, 0.4, 0)
        bw = int(F(40).getlength(badge)) + 80
        col = th["good"] if badge in ("CONFIRMED", "OFFICIAL") else th["a2"]
        pill(im, (W // 2 - bw // 2, 1020, W // 2 + bw // 2, 1100), col, p)
        text(im, (W // 2, 1060), badge, 40, th["tint"] if badge in ("CONFIRMED", "OFFICIAL") else WHITE,
             display=True, alpha=p)
    p, dy = rise(t, 0.1); text(im, (W // 2, 1180 + dy), d["headline"], 170, th["a1"], display=True, alpha=p, maxw=980)
    p, dy = rise(t, 0.4); text(im, (W // 2, 1340 + dy), d["subline"], 70, WHITE, alpha=p, maxw=980)
    p, dy = rise(t, 0.8); text(im, (W // 2, 1470 + dy), d["tagline"], 48, th["soft"], alpha=p, maxw=980)
    p, dy = rise(t, 1.2)
    btn = d.get("button", "")
    if btn:
        bw = int(F(42).getlength(btn)) + 110
        pill(im, (W // 2 - bw // 2, 1560, W // 2 + bw // 2, 1650), th["a2"], p)
        text(im, (W // 2, 1605), btn, 42, WHITE, alpha=p)
    return im


def s_stat(ctx, d, t):
    th = ctx.theme
    im = bg(ctx, 1.05, 0.8)
    tag(im, th, d["tag"])
    p, dy = rise(t, 0.1); text(im, (W // 2, 520 + dy), d["big"], 190, th["a1"], display=True, alpha=p, maxw=980)
    p, dy = rise(t, 0.3); text(im, (W // 2, 680 + dy), d["big_label"], 62, WHITE, alpha=p, maxw=980)
    p, dy = rise(t, 1.0)
    pill(im, (110, 820, 970, 1120), WHITE, 0.1 * p)
    text(im, (W // 2, 900 + dy), d["box_label"], 46, th["soft"], alpha=p)
    val = d["box_value"]
    m = re.match(r"^(\D*?)(\d[\d,]*(?:\.\d+)?)(.*)$", val)
    shown = val
    if m:
        pre, num, suf = m.groups()
        target = float(num.replace(",", ""))
        cur = target * ease((t - 1.0) / 1.2)
        body = f"{cur:.{len(num.split('.')[1])}f}" if "." in num else (indian(cur) if "," in num else str(int(round(cur))))
        shown = f"{pre}{body}{suf}"
    text(im, (W // 2, 1010 + dy), shown, 110, WHITE, display=True, alpha=p, maxw=800)
    p, dy = rise(t, 2.2); text(im, (W // 2, 1300 + dy), d["line1"], 56, WHITE, alpha=p, maxw=980)
    if d.get("line2"):
        p, dy = rise(t, 2.6); text(im, (W // 2, 1390 + dy), d["line2"], 44, th["soft"], alpha=p, maxw=980)
    footer(im, ctx)
    return im


def s_bars(ctx, d, t):
    th = ctx.theme
    im = bg(ctx, 1.05, 0.82)
    tag(im, th, d["tag"])
    p, dy = rise(t, 0.1); text(im, (W // 2, 330 + dy), d["title"], 66, WHITE, alpha=p, maxw=980)
    bars = d["bars"]; n = len(bars)
    step = 300 if n <= 3 else 220
    vmax = max(b["value"] for b in bars) or 1
    track = tuple(min(255, c + 24) for c in th["tint"])
    dr = ImageDraw.Draw(im)
    for i, b in enumerate(bars):
        y = 520 + i * step
        pr = ease((t - (0.5 + i * 0.7)) / 0.9)
        text(im, (90, y), b["label"], 64, th["a1"], "lm", display=True)
        maxw = 720
        bw = int(maxw * b["value"] / vmax * pr)
        dr.rounded_rectangle((90, y + 60, 90 + maxw, y + 130), 35, fill=track)
        if bw > 8:
            dr.rounded_rectangle((90, y + 60, 90 + bw, y + 130), 35, fill=th["good"] if i == n - 1 else th["a2"])
        v = b["value"] * pr
        label = f"{b['prefix']}{indian(v) if float(b['value']).is_integer() else f'{v:.1f}'}{b['suffix']}"
        if bw > 330:
            text(im, (90 + bw - 24, y + 95), label, 46, WHITE, "rm", display=True)
        else:
            text(im, (90 + bw + 20, y + 95), label, 46, WHITE, "lm", display=True)
    y_end = 520 + n * step
    t1 = 0.5 + 0.7 * n + 0.8
    p, dy = rise(t, t1); text(im, (W // 2, y_end + 30 + dy), d["footer1"], 72, th["good"], display=True, alpha=p, maxw=980)
    if d.get("footer2"):
        p, dy = rise(t, t1 + 0.4); text(im, (W // 2, y_end + 120 + dy), d["footer2"], 44, th["soft"], alpha=p, maxw=980)
    if d.get("footer3"):
        p, dy = rise(t, t1 + 0.9); text(im, (W // 2, y_end + 190 + dy), d["footer3"], 40, th["soft"], alpha=p, maxw=980)
    footer(im, ctx)
    return im


def s_checklist(ctx, d, t):
    th = ctx.theme
    im = bg(ctx, 1.08, 0.84)
    tag(im, th, d["tag"])
    p, dy = rise(t, 0.1); text(im, (W // 2, 340 + dy), d["title"], 84, WHITE, display=True, alpha=p, maxw=980)
    items = d["items"]; n = len(items)
    step = min(200, 860 // n)
    top = 560 + (max(0, 5 - n) * step) // 2  # few items: centre the list instead of hugging the title
    for i, s in enumerate(items):
        p, dy = rise(t, 0.6 + i * 0.9, 0.5, 40)
        y = top + i * step
        pill(im, (70, y - 70, 1010, y + 70), WHITE, 0.1 * p)
        dot(im, 135, y + dy, 30, th["good"], p)
        if p > 0.5:
            ImageDraw.Draw(im).line((118, y + dy, 132, y + 14 + dy, 152, y - 14 + dy), fill=th["tint"], width=8)
        text(im, (200, y + dy), s, 44, WHITE, "lm", alpha=p, maxw=780)
    if d.get("note"):
        p, dy = rise(t, 0.6 + n * 0.9 + 0.2); text(im, (W // 2, 1590 + dy), d["note"], 52, th["a2"], display=True, alpha=p, maxw=980)
    footer(im, ctx)
    return im


def s_steps(ctx, d, t):
    th = ctx.theme
    im = bg(ctx, 1.08, 0.84)
    tag(im, th, d["tag"])
    p, dy = rise(t, 0.1); text(im, (W // 2, 340 + dy), d["title"], 84, WHITE, display=True, alpha=p, maxw=980)
    steps = d["steps"]; n = len(steps)
    step = min(190, 1040 // n)
    half = min(62, step // 2 - 8)
    top = 520 + (max(0, 7 - n) * step) // 3
    for i, s in enumerate(steps):
        p, dy = rise(t, 0.5 + i * 0.85, 0.45, 40)
        y = top + i * step
        pill(im, (70, y - half, 1010, y + half), WHITE, 0.1 * p)
        dot(im, 135, y + dy, 40, th["good"] if i == n - 1 else th["a2"], p)
        text(im, (135, y + dy), str(i + 1), 50, WHITE, display=True, alpha=p)
        text(im, (215, y + dy), s, 40, WHITE, "lm", alpha=p, maxw=770)
    if d.get("note"):
        p, dy = rise(t, 0.5 + n * 0.85 + 0.3); text(im, (W // 2, 1625 + dy), d["note"], 46, th["a1"], alpha=p, maxw=980)
    footer(im, ctx)
    return im


def s_facts(ctx, d, t):
    """Key/value grid: release date, platforms, price, developer ..."""
    th = ctx.theme
    im = bg(ctx, 1.08, 0.84)
    tag(im, th, d["tag"])
    p, dy = rise(t, 0.1); text(im, (W // 2, 340 + dy), d["title"], 84, WHITE, display=True, alpha=p, maxw=980)
    rows = d["rows"]; n = len(rows)
    step = min(190, 1000 // n)
    half = min(70, step // 2 - 8)
    top = 520 + (max(0, 6 - n) * step) // 3
    for i, r in enumerate(rows):
        p, dy = rise(t, 0.5 + i * 0.55, 0.45, 40)
        y = top + i * step
        pill(im, (70, y - half, 1010, y + half), WHITE, 0.1 * p)
        text(im, (110, y + dy), str(r["label"]), 38, th["soft"], "lm", alpha=p, maxw=330)
        text(im, (970, y + dy), str(r["value"]), 48, WHITE, "rm", display=True, alpha=p, maxw=540)
    if d.get("note"):
        p, dy = rise(t, 0.5 + n * 0.55 + 0.6); text(im, (W // 2, 1625 + dy), d["note"], 46, th["a1"], alpha=p, maxw=980)
    footer(im, ctx)
    return im


def s_timeline(ctx, d, t):
    """Dated events along a vertical line (delays, announcements, launch dates)."""
    th = ctx.theme
    im = bg(ctx, 1.08, 0.84)
    tag(im, th, d["tag"])
    p, dy = rise(t, 0.1); text(im, (W // 2, 340 + dy), d["title"], 84, WHITE, display=True, alpha=p, maxw=980)
    ev = d["events"]; n = len(ev)
    step = min(210, 1000 // n)
    half = min(84, step // 2 - 8)
    top = 560 + (max(0, 5 - n) * step) // 3
    shown = ease((t - 0.5) / max(0.5, 0.85 * n))
    if n > 1:  # the line grows down as the events appear
        y_end = top + (n - 1) * step * shown
        ImageDraw.Draw(im).line((135, top, 135, y_end), fill=th["soft"], width=6)
    for i, e in enumerate(ev):
        p, dy = rise(t, 0.5 + i * 0.85, 0.45, 40)
        y = top + i * step
        pill(im, (200, y - half, 1010, y + half), WHITE, 0.1 * p)
        dot(im, 135, y + dy, 26, th["good"] if i == n - 1 else th["a2"], p)
        text(im, (235, y - 24 + dy), str(e["when"]), 46, th["a1"], "lm", display=True, alpha=p, maxw=740)
        text(im, (235, y + 28 + dy), str(e["what"]), 38, WHITE, "lm", alpha=p, maxw=740)
    if d.get("note"):
        p, dy = rise(t, 0.5 + n * 0.85 + 0.3); text(im, (W // 2, 1625 + dy), d["note"], 46, th["a1"], alpha=p, maxw=980)
    footer(im, ctx)
    return im


def s_cta(ctx, d, t):
    th = ctx.theme
    im = bg(ctx, 1.0 + 0.05 * t / 4.5, 0.6)
    p, dy = rise(t, 0.1); text(im, (W // 2, 520 + dy), d["line1"], 58, WHITE, alpha=p, maxw=980)
    p, dy = rise(t, 0.3); text(im, (W // 2, 620 + dy), d["line2"], 100, th["a1"], display=True, alpha=p, maxw=980)
    p, dy = rise(t, 0.7)
    pill(im, (110, 760, 970, 900), th["a2"], p)
    text(im, (W // 2, 830), d["url"], 70, WHITE, display=True, alpha=p, maxw=780)
    if d.get("note"):
        p, dy = rise(t, 1.2); text(im, (W // 2, 1010 + dy), d["note"], 52, th["soft"], alpha=p, maxw=980)
    p, dy = rise(t, 1.8); text(im, (W // 2, 1180 + dy), d["follow1"], 64, WHITE, display=True, alpha=p, maxw=980)
    p, dy = rise(t, 2.0); text(im, (W // 2, 1270 + dy), d["follow2"], 64, WHITE, display=True, alpha=p, maxw=980)
    p, dy = rise(t, 2.4)
    logo(im, ctx, W // 2, 1450 + dy, 720, p)
    text(im, (W // 2, 1618), SITE_URL.replace("https://", "").replace("http://", ""), 44, th["a1"], alpha=p)
    return im


# ---- footage ("clip") scenes: real video behind a label, caption and logo
def _clip_shade(ctx) -> Image.Image:
    if getattr(ctx, "_shade", None) is None:
        a = np.zeros((H, 1), dtype=np.uint8)
        for y in range(H):
            top = int(130 * max(0.0, 1 - y / 320))
            bot = 0 if y < 1000 else int(205 * min(1.0, (y - 1000) / 700))
            a[y, 0] = max(top, bot)
        layer = Image.new("RGBA", (W, H), (4, 10, 24, 0))
        layer.putalpha(Image.fromarray(np.repeat(a, W, axis=1), "L"))
        ctx._shade = layer
    return ctx._shade


def clip_overlay(im: Image.Image, ctx: Ctx, d: dict) -> Image.Image:
    im.paste(_clip_shade(ctx), (0, 0), _clip_shade(ctx))
    if d.get("label"):
        tag(im, ctx.theme, str(d["label"]).upper()[:34])
    footer(im, ctx)
    return im


def s_clip(ctx, d, t):
    """Graphic stand-in used when no footage could be fetched (no API key, offline, blocked site)."""
    th = ctx.theme
    im = bg(ctx, 1.0 + 0.05 * t / 4, 0.45)
    im.paste(ctx.rings(), (0, 0), ctx.rings())
    p, dy = rise(t, 0.1)
    text(im, (W // 2, 760 + dy), str(d.get("label", "")).upper(), 120, th["a1"], display=True, alpha=p, maxw=940)
    return clip_overlay(im, ctx, {})


def _bg_frames(path: Path, n: int):
    """Yields n RGB frames from a prepared background mp4 (holds the last frame if it runs short)."""
    pr = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-"], stdout=subprocess.PIPE)
    size, last = W * H * 3, None
    try:
        for _ in range(n):
            buf = pr.stdout.read(size)
            if len(buf) < size:
                buf = last if last else bytes(size)
            last = buf
            yield Image.frombuffer("RGB", (W, H), buf, "raw", "RGB", 0, 1).copy()
    finally:
        pr.stdout.close()
        pr.terminate()
        pr.wait()


def bg_frame(path: Path, t: float) -> Image.Image:
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-"], capture_output=True).stdout
    if len(out) < W * H * 3:
        return Image.new("RGB", (W, H), (0, 0, 0))
    return Image.frombuffer("RGB", (W, H), out[:W * H * 3], "raw", "RGB", 0, 1).copy()


SCENES = dict(hook=s_hook, stat=s_stat, bars=s_bars, checklist=s_checklist, steps=s_steps,
              facts=s_facts, timeline=s_timeline, cta=s_cta, clip=s_clip)


def render_frame(ctx: Ctx, sc: dict, t: float, dur: float) -> Image.Image:
    ratio = min(2.0, max(0.5, design_dur(sc) / dur))  # stretch animation to the narration
    return SCENES[sc["template"]](ctx, sc, t * ratio)


# ------------------------------------------------------------------ timing + captions
LEAD, PAD = 0.15, 0.45


def plan(scenes: list[dict], speech: list[float]):
    out, start = [], 0.0
    for i, (sc, sd) in enumerate(zip(scenes, speech)):
        lead = LEAD if i == 0 else 0.0
        dur = max(sd + PAD + lead, design_dur(sc) * 0.55)
        out.append(dict(start=start, dur=dur, speech_start=start + lead, speech=sd))
        start += dur
    return out, start


def _chunks(text_: str, maxw: int = 5) -> list[str]:
    w, out, i = text_.split(), [], 0
    while i < len(w):
        n = min(maxw, len(w) - i)
        if len(w) - i - n == 1:
            n += 1
        out.append(" ".join(w[i:i + n]))
        i += n
    return out


def captions(scenes: list[dict], pl: list[dict]) -> list[tuple[float, float, str]]:
    caps = []
    for sc, p in zip(scenes, pl):
        cs = _chunks(sc["narration_hinglish"])
        tot = sum(len(c) for c in cs) or 1
        t = p["speech_start"]
        for c in cs:
            du = p["speech"] * len(c) / tot
            caps.append((t, t + du, c))
            t += du
    return caps


def _wrap(s: str, f, maxw: int) -> list[str]:
    lines, cur = [], ""
    for w in s.split():
        tr = (cur + " " + w).strip()
        if f.getlength(tr) <= maxw:
            cur = tr
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def draw_caption(im, s: str | None):
    if not s:
        return im
    f = F(46)
    lines = _wrap(s, f, 920)
    h = len(lines) * 62 + 30
    y0 = 1788 - h
    pill(im, (70, y0, 1010, y0 + h), (4, 10, 24), 0.78, r=28)
    d = ImageDraw.Draw(im)
    for k, l in enumerate(lines):
        d.text((W // 2, y0 + 46 + k * 62), l, font=f, fill=WHITE, anchor="mm")
    return im


def _cap_at(caps, t):
    for a, b, c in caps:
        if a <= t < b:
            return c
    return None


# ------------------------------------------------------------------ encode
def mix_audio(pl: list[dict], wavs: list[Path], total: float, out_wav: Path, sr: int = 22050) -> None:
    mix = np.zeros(int(total * sr) + sr, dtype=np.float32)
    for p, wv in zip(pl, wavs):
        with wave.open(str(wv)) as r:
            assert r.getframerate() == sr, "all segments must be 22.05 kHz"
            x = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        st = int(p["speech_start"] * sr)
        mix[st:st + len(x)] += x
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())


def render_scenes(ctx: Ctx, scenes, pl, caps, workdir: Path, bgs: dict | None = None) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    files = []
    for k, (sc, p) in enumerate(zip(scenes, pl)):
        final = workdir / f"scene{k + 1}.mp4"
        tmp = workdir / f"scene{k + 1}.tmp.mp4"
        n = int(round(p["dur"] * FPS))
        vf = "fade=t=in:st=0:d=0.2" + ("" if k == len(scenes) - 1 else f",fade=t=out:st={p['dur'] - 0.2:.2f}:d=0.2")
        pr = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
        frames = _bg_frames(bgs[k], n) if bgs and k in bgs else None
        for i in range(n):
            tl = i / FPS
            if frames is not None:
                im = clip_overlay(next(frames), ctx, sc)
            else:
                im = render_frame(ctx, sc, tl, p["dur"])
            im = draw_caption(im, _cap_at(caps, p["start"] + tl))
            pr.stdin.write(im.tobytes())
        pr.stdin.close()
        if pr.wait() != 0:
            raise RuntimeError(f"ffmpeg failed on scene {k + 1}")
        os.replace(tmp, final)
        files.append(final)
        kind = sc["template"] + (" +footage" if bgs and k in bgs else (" (graphic fallback)" if sc["template"] == "clip" else ""))
        print(f"[render] scene {k + 1}/{len(scenes)} ({kind}) {p['dur']:.1f}s")
    lst = workdir / "list.txt"
    lst.write_text("".join(f"file '{f.name}'\n" for f in files))
    silent = workdir / "video_silent.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(silent)], check=True)
    return silent


def preview_frames(ctx: Ctx, scenes, pl, caps, out_dir: Path, bgs: dict | None = None) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for k, (sc, p) in enumerate(zip(scenes, pl)):
        t = p["dur"] * 0.85
        base = clip_overlay(bg_frame(bgs[k], t), ctx, sc) if bgs and k in bgs else render_frame(ctx, sc, t, p["dur"])
        draw_caption(base, _cap_at(caps, p["start"] + t)).save(
            out_dir / f"scene_{k + 1:02d}.png")
