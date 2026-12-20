#!/usr/bin/env python3
"""Wordless Christmas Eve gag, drawn with the Python standard library only.

Santa's reindeer has curled up in the snow for a nap, harness half on,
while Santa stands by the loaded sleigh checking his pocket watch.
The picture is rasterised on a small supersampled canvas of filled
shapes and encoded as a PNG with zlib + struct.  No text anywhere.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor (drawn at 2x, averaged down)


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Canvas:
    """Tiny RGB raster canvas: span-filled polygons/ellipses/thick lines."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= self.h:
            return
        if x0 < 0:
            x0 = 0
        if x1 > self.w - 1:
            x1 = self.w - 1
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            px = self.px
            r, g, b = color
            ia = 255 - alpha
            for i in range(base, base + n * 3, 3):
                px[i] = (r * alpha + px[i] * ia) // 255
                px[i + 1] = (g * alpha + px[i + 1] * ia) // 255
                px[i + 2] = (b * alpha + px[i + 2] * ia) // 255

    def rect(self, x, y, w, h, color, alpha=255):
        for yy in range(int(round(y)), int(round(y + h))):
            self.span(yy, int(round(x)), int(round(x + w)) - 1, color, alpha)

    def polygon(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.h - 1, int(math.ceil(max(ys))))
        edges = []
        n = len(pts)
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if yy1 != yy2:
                edges.append((x1, yy1, x2, yy2))
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for x1, yy1, x2, yy2 in edges:
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(math.ceil(xs[i] - 0.5)),
                          int(math.floor(xs[i + 1] - 0.5)), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0, alpha=255):
        if rot == 0.0:
            y0 = max(0, int(math.floor(cy - ry)))
            y1 = min(self.h - 1, int(math.ceil(cy + ry)))
            for y in range(y0, y1 + 1):
                t = (y + 0.5 - cy) / ry
                if -1.0 < t < 1.0:
                    dx = rx * math.sqrt(1.0 - t * t)
                    self.span(y, int(math.ceil(cx - dx - 0.5)),
                              int(math.floor(cx + dx - 0.5)), color, alpha)
        else:
            ca, sa = math.cos(rot), math.sin(rot)
            pts = []
            steps = 56
            for i in range(steps):
                a = 2.0 * math.pi * i / steps
                ex, ey = rx * math.cos(a), ry * math.sin(a)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.polygon(pts, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha=alpha)

    def rrect(self, x, y, w, h, rad, color, alpha=255):
        rad = min(rad, w / 2.0, h / 2.0)
        pts = []
        corners = [(x + w - rad, y + rad, -90), (x + w - rad, y + h - rad, 0),
                   (x + rad, y + h - rad, 90), (x + rad, y + rad, 180)]
        for cx, cy, start in corners:
            for i in range(9):
                a = math.radians(start + i * 11.25)
                pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.polygon(pts, color, alpha)

    def line(self, pts, width, color, alpha=255):
        """Thick polyline with round joints and caps."""
        r = width / 2.0
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length * r, dx / length * r
            self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
        for x, y in pts:
            self.circle(x, y, r, color, alpha)

    def curve(self, p0, p1, p2, width, color, alpha=255):
        """Quadratic Bezier thick stroke."""
        pts = []
        for i in range(25):
            t = i / 24.0
            mt = 1.0 - t
            pts.append((mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
                        mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]))
        self.line(pts, width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255):
        pts = []
        steps = max(8, int(abs(a1 - a0) / 8))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.line(pts, width, color, alpha)

    def downsample(self, factor):
        ow, oh = self.w // factor, self.h // factor
        out = bytearray(ow * oh * 3)
        src = self.px
        stride = self.w * 3
        for y in range(oh):
            r0 = (y * factor) * stride
            r1 = r0 + stride
            o = y * ow * 3
            for x in range(ow):
                i = r0 + x * factor * 3
                j = r1 + x * factor * 3
                out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3] + 2) >> 2
                out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4] + 2) >> 2
                out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5] + 2) >> 2
                o += 3
        return ow, oh, bytes(out)


def save_png(path, w, h, rgb):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------- palette
SKY_TOP = (16, 24, 64)
SKY_MID = (38, 48, 105)
SKY_LOW = (96, 84, 138)
MOON = (250, 240, 205)
STAR = (255, 246, 210)
HILL_FAR = (74, 78, 128)
HILL_NEAR = (104, 112, 160)
SNOW = (238, 244, 252)
SNOW_SHADE = (186, 203, 232)
SNOW_DEEP = (150, 172, 214)
PINE = (22, 66, 62)
PINE_DARK = (15, 48, 48)
TRUNK = (84, 54, 34)
FUR = (146, 92, 52)
FUR_DARK = (104, 62, 34)
FUR_DEEP = (76, 44, 24)
FUR_LIGHT = (196, 140, 88)
CREAM = (240, 214, 170)
ANTLER = (196, 158, 110)
ANTLER_DARK = (150, 114, 74)
NOSE = (196, 62, 58)
RED = (196, 38, 44)
RED_DARK = (150, 26, 34)
RED_DEEP = (112, 18, 28)
GOLD = (244, 184, 64)
GOLD_DARK = (196, 138, 36)
GREEN = (38, 128, 84)
GREEN_DARK = (26, 96, 62)
TEAL = (36, 130, 140)
PURPLE = (122, 74, 150)
SKIN = (250, 196, 156)
SKIN_SHADE = (238, 168, 124)
WHITE = (252, 250, 246)
BEARD_SHADE = (214, 220, 232)
BLACK = (34, 30, 38)
BUBBLE = (206, 230, 250)


class Painter:
    """Draws in final-image coordinates, scaled onto the big canvas."""

    def __init__(self, canvas, scale):
        self.c = canvas
        self.s = scale

    def _p(self, pts):
        return [(x * self.s, y * self.s) for x, y in pts]

    def rect(self, x, y, w, h, color, alpha=255):
        s = self.s
        self.c.rect(x * s, y * s, w * s, h * s, color, alpha)

    def polygon(self, pts, color, alpha=255):
        self.c.polygon(self._p(pts), color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0, alpha=255):
        s = self.s
        self.c.ellipse(cx * s, cy * s, rx * s, ry * s, color, rot, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha=alpha)

    def rrect(self, x, y, w, h, rad, color, alpha=255):
        s = self.s
        self.c.rrect(x * s, y * s, w * s, h * s, rad * s, color, alpha)

    def line(self, pts, width, color, alpha=255):
        self.c.line(self._p(pts), width * self.s, color, alpha)

    def curve(self, p0, p1, p2, width, color, alpha=255):
        s = self.s
        self.c.curve((p0[0] * s, p0[1] * s), (p1[0] * s, p1[1] * s),
                     (p2[0] * s, p2[1] * s), width * s, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255):
        s = self.s
        self.c.arc(cx * s, cy * s, rx * s, ry * s, a0, a1, width * s, color, alpha)


def pine(p, x, base, h, color, snow=True):
    w = h * 0.42
    p.rect(x - h * 0.035, base - h * 0.12, h * 0.07, h * 0.12, TRUNK)
    tiers = [(0.0, 1.0), (0.30, 0.78), (0.58, 0.54)]
    for lift, scale in tiers:
        tw = w * scale
        top = base - h * (lift + 0.46)
        bot = base - h * lift - h * 0.06
        p.polygon([(x, top), (x + tw / 2, bot), (x - tw / 2, bot)], color)
        if snow:
            p.polygon([(x, top), (x + tw * 0.20, top + (bot - top) * 0.34),
                       (x - tw * 0.20, top + (bot - top) * 0.34)], SNOW, 190)


def gift(p, x, y, w, h, box, ribbon):
    p.rrect(x, y, w, h, 7, mix(box, BLACK, 0.18))
    p.rrect(x, y, w, h - 5, 7, box)
    p.rect(x + w / 2 - 6, y, 12, h, ribbon)
    p.rect(x, y + h * 0.32, w, 9, ribbon)
    p.ellipse(x + w / 2 - 13, y - 6, 14, 8, ribbon, rot=-0.5)
    p.ellipse(x + w / 2 + 13, y - 6, 14, 8, ribbon, rot=0.5)
    p.circle(x + w / 2, y - 4, 6, mix(ribbon, WHITE, 0.25))


def bell(p, x, y, r=11):
    p.circle(x, y, r, GOLD_DARK)
    p.circle(x - 1, y - 2, r - 2, GOLD)
    p.circle(x - r * 0.35, y - r * 0.4, r * 0.28, (255, 232, 160))
    p.line([(x - r * 0.55, y + r * 0.45), (x + r * 0.55, y + r * 0.45)],
           3, GOLD_DARK)


def draw(p):
    # ------------------------------------------------------------ sky
    for y in range(SIZE):
        t = y / SIZE
        if t < 0.55:
            col = mix(SKY_TOP, SKY_MID, t / 0.55)
        else:
            col = mix(SKY_MID, SKY_LOW, (t - 0.55) / 0.45)
        p.rect(0, y, SIZE, 1, col)

    # deterministic stars
    seed = 20261224
    for _ in range(190):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = seed % 1024
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = seed % 560
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        r = 1.2 + (seed % 3) * 0.9
        fade = max(70, 255 - y // 3)
        p.circle(x, y, r, STAR, fade)
        if seed % 17 == 0:
            p.line([(x - 8, y), (x + 8, y)], 2, STAR, 150)
            p.line([(x, y - 8), (x, y + 8)], 2, STAR, 150)

    # moon with a warm halo, upper left
    for r, a in ((112, 14), (92, 22), (80, 34)):
        p.circle(152, 148, r, (250, 232, 180), a)
    p.circle(152, 148, 66, mix(MOON, SKY_MID, 0.18))
    p.circle(148, 144, 64, MOON)
    for cx, cy, r in ((126, 122, 11), (176, 168, 14), (158, 104, 8),
                      (120, 172, 7), (188, 128, 6)):
        p.circle(cx, cy, r, mix(MOON, (196, 186, 150), 0.55))

    # ------------------------------------------------------- landscape
    p.ellipse(180, 742, 430, 150, HILL_FAR)
    p.ellipse(860, 728, 420, 160, HILL_FAR)
    p.ellipse(520, 786, 560, 150, HILL_NEAR)
    pine(p, 66, 700, 250, PINE_DARK)
    pine(p, 128, 716, 190, PINE)
    pine(p, 952, 706, 235, PINE_DARK)
    pine(p, 892, 720, 165, PINE)
    pine(p, 300, 700, 120, PINE_DARK)
    # snow field
    p.ellipse(512, 1085, 780, 405, SNOW_SHADE)
    p.ellipse(512, 1072, 780, 405, SNOW)
    p.ellipse(210, 905, 300, 62, SNOW_SHADE, alpha=110)
    p.ellipse(830, 930, 300, 58, SNOW_SHADE, alpha=110)
    p.ellipse(520, 872, 430, 66, (255, 255, 255), alpha=120)

    # soft contact shadows
    p.ellipse(375, 852, 265, 42, SNOW_DEEP, alpha=150)
    p.ellipse(745, 828, 95, 24, SNOW_DEEP, alpha=150)
    p.ellipse(868, 822, 165, 30, SNOW_DEEP, alpha=150)

    # ------------------------------------------------------------ sleigh
    # gift sack and presents piled behind Santa
    p.ellipse(905, 545, 92, 86, GREEN_DARK)
    p.ellipse(898, 536, 88, 82, GREEN)
    p.polygon([(852, 486), (884, 448), (916, 478), (946, 452), (958, 492),
               (852, 492)], GREEN_DARK)
    gift(p, 796, 500, 92, 76, TEAL, GOLD)
    gift(p, 884, 452, 96, 84, RED, CREAM)
    gift(p, 822, 428, 78, 66, PURPLE, GOLD)
    gift(p, 912, 548, 72, 58, GOLD_DARK, RED)
    # sleigh body: curved red hull with a scrolled front (left)
    p.polygon([(742, 596), (800, 618), (990, 606), (996, 640), (962, 722),
               (900, 748), (800, 748), (752, 712), (736, 648)], RED_DEEP)
    p.polygon([(744, 588), (802, 610), (990, 598), (994, 630), (958, 710),
               (898, 736), (802, 736), (756, 702), (740, 640)], RED)
    p.curve((744, 592), (862, 622), (990, 602), 13, GOLD)
    p.curve((762, 700), (862, 732), (952, 700), 9, GOLD_DARK)
    p.arc(748, 600, 34, 34, 90, 430, 15, RED_DARK)
    p.arc(748, 600, 34, 34, 90, 430, 8, GOLD)
    p.circle(748, 600, 9, GOLD)
    for x in (812, 872, 932):
        bell(p, x, 652, 10)
    # runners and struts
    p.line([(790, 736), (782, 792)], 11, GOLD_DARK)
    p.line([(930, 730), (938, 792)], 11, GOLD_DARK)
    p.curve((726, 764), (748, 806), (820, 810), 12, GOLD_DARK)
    p.line([(812, 810), (982, 810)], 12, GOLD_DARK)
    p.curve((726, 764), (748, 806), (820, 810), 6, GOLD)
    p.line([(812, 810), (982, 810)], 6, GOLD)
    # lantern hanging at the sleigh's rear corner
    for r, a in ((58, 26), (42, 40)):
        p.circle(968, 548, r, (255, 196, 92), a)
    p.line([(986, 602), (968, 522)], 6, GOLD_DARK)
    p.rrect(950, 528, 36, 48, 8, GOLD_DARK)
    p.rrect(956, 536, 24, 32, 6, (255, 214, 120))
    p.circle(968, 552, 8, (255, 246, 200))
    p.polygon([(946, 532), (968, 512), (990, 532)], RED_DARK)

    # ------------------------------------------------------------- Santa
    sx = 742
    # legs and boots (one boot lifted, toe tapping)
    p.line([(sx - 26, 676), (sx - 34, 772)], 40, RED_DARK)
    p.line([(sx + 30, 676), (sx + 58, 752)], 40, RED_DARK)
    p.rrect(sx - 62, 766, 62, 30, 13, BLACK)                 # planted boot
    p.polygon([(sx + 38, 742), (sx + 92, 766), (sx + 96, 788),
               (sx + 44, 782), (sx + 30, 762)], BLACK)       # tapping boot
    for r in (16, 27):
        p.arc(sx + 82, 800, r, r * 0.55, 15, 165, 5, GOLD, 210)
    # coat
    p.polygon([(sx - 66, 520), (sx + 66, 520), (sx + 82, 700),
               (sx - 82, 700)], RED_DEEP)
    p.polygon([(sx - 62, 512), (sx + 62, 512), (sx + 76, 692),
               (sx - 76, 692)], RED)
    p.polygon([(sx - 73, 676), (sx + 73, 676), (sx + 76, 692),
               (sx - 76, 692)], RED_DARK)
    p.rect(sx - 8, 512, 16, 96, WHITE)
    for by in (656, 672):
        p.circle(sx, by, 5, GOLD)
    p.rect(sx - 72, 606, 144, 34, BLACK)
    p.rrect(sx - 24, 604, 48, 38, 7, GOLD)
    p.rrect(sx - 14, 612, 28, 22, 5, BLACK)
    # arm on hip (left), arm out holding the watch (right)
    p.curve((sx - 58, 536), (sx - 122, 592), (sx - 80, 648), 42, RED_DARK)
    p.curve((sx - 58, 532), (sx - 118, 588), (sx - 78, 644), 36, RED)
    p.circle(sx - 80, 638, 19, WHITE)
    p.circle(sx - 78, 646, 16, SKIN)
    p.curve((sx + 56, 536), (sx + 116, 566), (sx + 128, 616), 42, RED_DARK)
    p.curve((sx + 56, 532), (sx + 112, 562), (sx + 124, 612), 36, RED)
    p.circle(sx + 122, 610, 19, WHITE)
    p.circle(sx + 126, 618, 17, SKIN)
    # pocket-watch chain from belt to hand, then the watch itself
    p.curve((sx + 30, 630), (sx + 92, 664), (sx + 124, 636), 5, GOLD_DARK)
    wx, wy = sx + 130, 652
    p.circle(wx, wy, 31, GOLD_DARK)
    p.circle(wx, wy, 28, GOLD)
    p.circle(wx, wy, 22, WHITE)
    for a in range(0, 360, 30):
        rad = math.radians(a)
        p.circle(wx + 17 * math.cos(rad), wy + 17 * math.sin(rad), 2.2, BLACK)
    p.line([(wx, wy), (wx - 4, wy - 15)], 4, BLACK)
    p.line([(wx, wy), (wx + 13, wy + 6)], 4, BLACK)
    p.circle(wx, wy, 3.5, RED)
    p.rrect(wx - 7, wy - 40, 14, 12, 4, GOLD_DARK)
    # head, beard, hat
    p.polygon([(sx - 48, 500), (sx + 48, 500), (sx + 34, 592),
               (sx, 628), (sx - 34, 592)], BEARD_SHADE)
    p.polygon([(sx - 46, 496), (sx + 46, 496), (sx + 32, 586),
               (sx, 620), (sx - 32, 586)], WHITE)
    p.ellipse(sx, 512, 46, 34, WHITE)
    p.circle(sx, 470, 50, SKIN_SHADE)
    p.circle(sx, 466, 49, SKIN)
    p.ellipse(sx - 34, 492, 17, 12, (246, 150, 130), alpha=170)
    p.ellipse(sx + 34, 492, 17, 12, (246, 150, 130), alpha=170)
    p.circle(sx, 486, 11, SKIN_SHADE)                        # nose
    p.ellipse(sx, 516, 30, 20, WHITE)                        # moustache
    p.ellipse(sx - 15, 510, 17, 10, WHITE, rot=0.45)
    p.ellipse(sx + 15, 510, 17, 10, WHITE, rot=-0.45)
    # eyes glancing down at the watch
    p.circle(sx - 19, 462, 5.5, BLACK)
    p.circle(sx + 21, 462, 5.5, BLACK)
    p.circle(sx - 17, 460, 1.8, WHITE)
    p.circle(sx + 23, 460, 1.8, WHITE)
    # hat flopping to one side
    p.polygon([(sx - 54, 442), (sx - 44, 378), (sx - 2, 346),
               (sx + 58, 360), (sx + 88, 420), (sx + 54, 444)], RED_DARK)
    p.polygon([(sx - 52, 440), (sx - 40, 384), (sx, 354),
               (sx + 54, 368), (sx + 82, 418), (sx + 52, 440)], RED)
    p.circle(sx + 86, 428, 19, WHITE)
    p.rrect(sx - 58, 424, 116, 30, 15, WHITE)

    # ---------------------------------------------------------- reindeer
    # far antler + far ear (behind everything of the deer)
    p.line([(512, 566), (470, 486), (452, 408)], 15, ANTLER_DARK)
    p.line([(478, 500), (420, 462)], 11, ANTLER_DARK)
    p.line([(462, 448), (404, 430)], 10, ANTLER_DARK)
    p.line([(452, 408), (424, 356)], 9, ANTLER_DARK)
    p.line([(452, 408), (486, 364)], 9, ANTLER_DARK)
    p.ellipse(496, 584, 40, 18, FUR_DARK, rot=-0.7)

    # cushion the head rests on
    p.ellipse(548, 758, 118, 40, RED_DEEP)
    p.ellipse(548, 748, 118, 40, RED)
    p.ellipse(548, 740, 104, 30, mix(RED, WHITE, 0.16))
    for x in (472, 512, 552, 592, 624):
        p.circle(x, 756, 5, GOLD)

    # body, curled up asleep
    p.ellipse(352, 738, 238, 122, FUR_DEEP, rot=-0.05)
    p.ellipse(352, 728, 236, 120, FUR, rot=-0.05)
    p.ellipse(318, 756, 180, 82, FUR_LIGHT, alpha=120)
    p.ellipse(392, 776, 150, 62, CREAM, alpha=150)          # pale belly
    p.ellipse(228, 714, 104, 98, FUR, rot=0.15)             # haunch
    p.ellipse(228, 700, 88, 80, FUR_LIGHT, alpha=110)
    # slipped festive blanket draped over the back, wavy fringed hem
    p.polygon([(198, 672), (258, 634), (344, 622), (428, 650), (414, 706),
               (386, 720), (352, 728), (318, 730), (284, 726), (252, 718),
               (226, 706), (204, 696)], GREEN_DARK)
    p.polygon([(206, 668), (262, 634), (344, 624), (420, 650), (406, 698),
               (380, 712), (348, 720), (316, 722), (284, 718), (254, 710),
               (230, 698), (212, 690)], GREEN)
    p.curve((248, 642), (262, 676), (258, 712), 8, RED, 170)
    p.curve((330, 628), (340, 664), (336, 700), 8, RED, 170)
    p.curve((214, 684), (312, 664), (412, 676), 8, GOLD, 170)
    p.curve((206, 668), (310, 618), (420, 650), 11, CREAM)
    # tail
    p.ellipse(128, 706, 34, 24, FUR_DARK, rot=0.7)
    p.ellipse(122, 700, 26, 18, CREAM, rot=0.7)
    # folded legs with hooves tucked in front
    p.curve((238, 806), (340, 848), (452, 842), 46, FUR_DARK)
    p.curve((238, 798), (340, 838), (452, 832), 40, FUR)
    p.ellipse(472, 830, 30, 19, FUR_DEEP, rot=-0.15)
    p.curve((452, 770), (540, 800), (612, 792), 42, FUR_DARK)
    p.curve((452, 762), (540, 790), (612, 782), 36, FUR)
    p.ellipse(632, 780, 29, 18, FUR_DEEP, rot=-0.1)
    p.curve((430, 806), (516, 836), (588, 830), 38, FUR_DARK)
    p.curve((430, 798), (516, 826), (588, 820), 32, FUR_LIGHT)
    p.ellipse(606, 818, 27, 17, FUR_DEEP, rot=-0.1)

    # neck and head resting sideways on the cushion
    p.ellipse(500, 678, 96, 74, FUR, rot=0.55)
    p.ellipse(548, 648, 104, 80, FUR_DEEP, rot=0.32)
    p.ellipse(546, 640, 102, 78, FUR, rot=0.32)
    p.ellipse(522, 606, 66, 44, FUR_LIGHT, alpha=130, rot=0.32)
    # near ear, flopped
    p.ellipse(478, 596, 46, 20, FUR_DARK, rot=-0.85)
    p.ellipse(482, 594, 34, 13, (226, 158, 140), rot=-0.85)
    # muzzle and dimmed red nose
    p.ellipse(622, 682, 62, 46, CREAM, rot=0.3)
    p.ellipse(618, 676, 56, 40, mix(CREAM, WHITE, 0.3), rot=0.3)
    p.circle(664, 664, 27, mix(NOSE, BLACK, 0.22))
    p.circle(662, 662, 25, NOSE)
    p.ellipse(652, 650, 9, 6, (255, 190, 180), rot=-0.6)
    p.curve((606, 706), (630, 716), (652, 706), 5, FUR_DEEP)  # sleepy smile
    p.ellipse(566, 678, 20, 13, (240, 150, 128), alpha=160)   # blush
    # closed eye with lashes, peaceful brow
    p.curve((540, 630), (562, 646), (590, 632), 7, FUR_DEEP)
    p.line([(552, 640), (546, 652)], 5, FUR_DEEP)
    p.line([(572, 642), (570, 654)], 5, FUR_DEEP)
    p.curve((538, 606), (562, 596), (588, 604), 7, FUR_DARK)
    # near antler, big and branching
    p.line([(528, 578), (500, 492), (492, 402)], 17, ANTLER_DARK)
    p.line([(528, 578), (502, 494), (494, 404)], 13, ANTLER)
    p.line([(510, 518), (446, 478)], 12, ANTLER)
    p.line([(446, 478), (424, 438)], 9, ANTLER)
    p.line([(500, 456), (436, 436)], 11, ANTLER)
    p.line([(492, 402), (458, 342)], 10, ANTLER)
    p.line([(492, 402), (528, 350)], 10, ANTLER)
    p.line([(498, 430), (548, 402)], 10, ANTLER)
    # a sprig of holly caught in the antler
    p.ellipse(512, 470, 20, 10, GREEN, rot=-0.7)
    p.ellipse(534, 462, 20, 10, GREEN_DARK, rot=0.5)
    for dx, dy in ((522, 478), (536, 484), (524, 490)):
        p.circle(dx, dy, 7, RED)

    # harness: one strap on (with bells), the rest undone
    p.curve((472, 640), (500, 728), (486, 816), 36, RED_DEEP)
    p.curve((472, 640), (500, 728), (486, 816), 29, RED)
    p.curve((472, 640), (500, 728), (486, 816), 7, GOLD)
    for x, y in ((486, 676), (496, 724), (494, 772)):
        bell(p, x, y, 13)
    # collar around the neck
    p.curve((470, 612), (522, 664), (566, 724), 26, RED_DEEP)
    p.curve((470, 612), (522, 664), (566, 724), 20, RED)
    bell(p, 522, 682, 13)
    bell(p, 548, 712, 12)
    # loose strap dangling from the harness, trailing through the snow
    # toward the sleigh, buckle end unfastened
    p.curve((492, 800), (560, 872), (648, 866), 20, RED_DEEP)
    p.curve((492, 800), (560, 866), (648, 860), 15, RED)
    p.curve((648, 860), (700, 856), (726, 830), 15, RED)
    p.rrect(716, 806, 40, 30, 7, GOLD_DARK)
    p.rrect(724, 813, 24, 16, 5, SNOW)
    bell(p, 600, 862, 11)
    bell(p, 676, 852, 11)
    # second loose end flopped over the back
    p.curve((430, 636), (478, 606), (520, 622), 16, RED_DARK)
    p.circle(524, 624, 9, GOLD_DARK)

    # snore bubbles drifting up from the nose, crescents inside
    for cx, cy, r in ((688, 600, 17), (664, 532, 25), (622, 448, 34),
                      (566, 352, 44)):
        p.circle(cx, cy, r, BUBBLE, 90)
        p.arc(cx, cy, r - 3, r - 3, 140, 320, 4, WHITE, 190)
        p.circle(cx - r * 0.08, cy, r * 0.50, (250, 240, 205), 200)
        p.circle(cx + r * 0.22, cy - r * 0.12, r * 0.44, (46, 58, 108), 225)

    # foreground storytelling: Santa's footprints pacing in the snow,
    # an untouched carrot by the sleeper, a gift that tumbled off
    for fx, fy, rot in ((640, 902, 0.4), (706, 934, -0.3), (782, 908, 0.4),
                        (852, 942, -0.3), (560, 946, -0.35), (478, 918, 0.35)):
        p.ellipse(fx, fy, 26, 11, SNOW_DEEP, rot=rot, alpha=140)
        p.ellipse(fx, fy - 3, 22, 8, SNOW_SHADE, rot=rot, alpha=140)
    p.polygon([(158, 886), (268, 906), (162, 924)], (232, 122, 40))
    p.polygon([(158, 886), (268, 906), (160, 908)], (246, 146, 62))
    p.line([(196, 894), (200, 910)], 5, (196, 92, 30))
    p.line([(226, 900), (228, 912)], 5, (196, 92, 30))
    p.ellipse(138, 888, 28, 11, GREEN, rot=-0.6)
    p.ellipse(136, 916, 28, 11, GREEN_DARK, rot=0.5)
    p.ellipse(142, 902, 26, 10, GREEN, rot=0.05)
    gift(p, 884, 902, 76, 60, TEAL, RED)
    p.ellipse(922, 968, 58, 12, SNOW_DEEP, alpha=120)

    # gentle snowfall over everything
    seed = 987654321
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = seed % 1024
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = seed % 1024
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        p.circle(x, y, 1.6 + (seed % 3), WHITE, 130 + seed % 100)


def main():
    canvas = Canvas(SIZE * SS, SIZE * SS)
    draw(Painter(canvas, SS))
    w, h, rgb = canvas.downsample(SS)
    try:
        os.makedirs("/output", exist_ok=True)
        save_png("/output/entry.png", w, h, rgb)
    except OSError:
        os.makedirs("output", exist_ok=True)
        save_png(os.path.join("output", "entry.png"), w, h, rgb)


if __name__ == "__main__":
    main()
