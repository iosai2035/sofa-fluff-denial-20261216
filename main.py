#!/usr/bin/env python3
"""Sofa Fluff Denial -- a 1024x1024 editorial-cartoon picture.

A golden retriever sits proudly amid the exploded stuffing of a sofa
cushion, one paw raised in an oath, insisting: "I NEVER TOUCHED IT."

Pure Python standard library: a small supersampling rasterizer (drawn at
2x, box-downscaled for anti-aliasing) plus a hand-rolled PNG encoder
(zlib + struct).  No Pillow, no network, fully deterministic.
"""

import math
import os
import random
import struct
import zlib

# --------------------------------------------------------------------------
# Canvas: RGB framebuffer at SS x the output size, logical coords 0..1024.
# --------------------------------------------------------------------------

SS = 2
OUT = 1024
W = OUT * SS
H = OUT * SS


def C(hexstr):
    """'#rrggbb' -> bytes of length 3."""
    return bytes((int(hexstr[1:3], 16), int(hexstr[3:5], 16),
                  int(hexstr[5:7], 16)))


INK = C("#452a18")          # warm dark-brown outline
WALL_TOP = (38, 112, 108)
WALL_BOT = (84, 160, 148)
FLOOR = C("#a96f42")
FLOOR_D = C("#8f5a33")
RUG = C("#8e3b3b")
RUG_RING = C("#e8cf9f")
SOFA = C("#c65b39")
SOFA_D = C("#a04427")
SOFA_L = C("#da7c52")
SOFA_SEAT = C("#cf6a42")
HOLE = C("#5a2417")
FLUFF = C("#ffffff")
FLUFF_SH = C("#cfe0e2")
FLUFF_LN = C("#a9c4c8")
DOG = C("#eda94f")
DOG_D = C("#cf842f")
DOG_EAR = C("#bd7226")
CREAM = C("#fff1d2")
NOSE = C("#3a2418")
PINK = C("#e88a7a")
COLLAR = C("#1f6f6a")
GOLD_TAG = C("#f2c94c")
LAMP_SHADE = C("#f4d58a")
FRAME_WOOD = C("#6e4525")


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    # -- low level ------------------------------------------------------
    def span(self, y, x0, x1, col):
        if y < 0 or y >= H:
            return
        if x0 < 0:
            x0 = 0
        if x1 >= W:
            x1 = W - 1
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = col * n

    def fill_rect(self, x, y, w, h, col):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        for yy in range(max(0, y0), min(H, y1 + 1)):
            self.span(yy, x0, x1, col)

    def fill_ellipse(self, cx, cy, rx, ry, col):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(max(0, y0), min(H, y1 + 1)):
            t = (yy + 0.5 - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self.span(yy, int(cx - dx), int(cx + dx), col)

    def fill_poly(self, pts, col):
        """Scanline polygon fill; pts in logical coords."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(p)
        for yy in range(max(0, y0), min(H, y1 + 1)):
            yc = yy + 0.5
            xs = []
            for i in range(n):
                x1, y1e = p[i]
                x2, y2e = p[(i + 1) % n]
                if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                    xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i]), int(xs[i + 1]), col)

    def thick_line(self, p1, p2, width, col):
        """Capsule: offset quad plus round caps."""
        x1, y1 = p1
        x2, y2 = p2
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
        self.fill_poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                        (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
        self.fill_ellipse(x1, y1, width / 2.0, width / 2.0, col)
        self.fill_ellipse(x2, y2, width / 2.0, width / 2.0, col)

    def polyline(self, pts, width, col, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for a, b in zip(seq, seq[1:]):
            self.thick_line(a, b, width, col)

    def rounded_rect(self, x, y, w, h, r, col):
        self.fill_rect(x + r, y, w - 2 * r, h, col)
        self.fill_rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                        (x + r, y + h - r), (x + w - r, y + h - r)):
            self.fill_ellipse(cx, cy, r, r, col)

    def stroke_rounded_rect(self, x, y, w, h, r, width, col):
        pts = []
        corners = [(x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                   (x + r, y + h - r, 90), (x + r, y + r, 180)]
        for cx, cy, a0 in corners:
            for i in range(9):
                a = math.radians(a0 + i * 11.25)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polyline(pts, width, col, closed=True)

    def ellipse_pts(self, cx, cy, rx, ry, rot=0.0, n=56):
        ca, sa = math.cos(rot), math.sin(rot)
        pts = []
        for i in range(n):
            a = 2.0 * math.pi * i / n
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        return pts

    def blob(self, pts, col, outline=None, width=7.0):
        """Smooth closed Catmull-Rom shape through pts, filled + outlined."""
        sm = catmull(pts, closed=True, per=10)
        self.fill_poly(sm, col)
        if outline is not None:
            self.polyline(sm, width, outline, closed=True)
        return sm

    def curve(self, pts, width, col):
        """Smooth open Catmull-Rom stroke through pts."""
        self.polyline(catmull(pts, closed=False, per=12), width, col)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col):
        n = max(8, int(abs(a1 - a0) / 6))
        pts = []
        for i in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * i / n)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, width, col)


def catmull(pts, closed, per):
    """Catmull-Rom spline sampling through pts."""
    if closed:
        ext = [pts[-1]] + list(pts) + [pts[0], pts[1]]
        segs = len(pts)
    else:
        ext = [pts[0]] + list(pts) + [pts[-1]]
        segs = len(pts) - 1
    out = []
    for i in range(segs):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for j in range(per):
            t = j / per
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                       + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                       + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    if not closed:
        out.append(pts[-1])
    return out


# --------------------------------------------------------------------------
# 5x7 bitmap font (hand-defined) for the speech bubble.
# --------------------------------------------------------------------------

FONT = {
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "E": ["11111", "10000", "11110", "10000", "10000", "10000", "11111"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def draw_text(cv, text, cx, cy, scale, col):
    """Centered bitmap text; each font pixel is a soft round dot."""
    w = len(text) * 6 * scale - scale
    x0 = cx - w / 2.0
    y0 = cy - 3.5 * scale
    for ci, ch in enumerate(text):
        glyph = FONT[ch]
        for row in range(7):
            for col_i in range(5):
                if glyph[row][col_i] == "1":
                    px = x0 + (ci * 6 + col_i) * scale + scale / 2.0
                    py = y0 + row * scale + scale / 2.0
                    cv.fill_ellipse(px, py, scale * 0.69, scale * 0.69, col)


# --------------------------------------------------------------------------
# Scene pieces
# --------------------------------------------------------------------------

def fluff(cv, cx, cy, r, rng, puffs=7):
    """A cloud of cushion stuffing: shadow layer, white puffs, swirl lines."""
    centers = []
    for _ in range(puffs):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(0, r * 0.55)
        centers.append((cx + d * math.cos(a), cy + d * math.sin(a) * 0.7,
                        r * rng.uniform(0.38, 0.62)))
    centers.append((cx, cy, r * 0.66))
    for x, y, rr in centers:                      # soft blue-grey underlay
        cv.fill_ellipse(x, y + rr * 0.22, rr, rr * 0.88, FLUFF_SH)
    for x, y, rr in centers:
        cv.fill_ellipse(x, y, rr, rr * 0.88, FLUFF)
    for x, y, rr in centers[::3]:                 # sparse, varied swirls
        a0 = rng.uniform(150, 260)
        cv.arc(x, y, rr * 0.42, rr * 0.33, a0, a0 + rng.uniform(90, 150),
               max(2.0, r * 0.04), FLUFF_LN)


def room(cv):
    # wall gradient
    for i in range(256):
        t = i / 255.0
        col = bytes(int(WALL_TOP[k] + (WALL_BOT[k] - WALL_TOP[k]) * t)
                    for k in range(3))
        cv.fill_rect(0, i * 3, OUT, 3, col)
    # floor + planks
    cv.fill_rect(0, 768, OUT, OUT - 768, FLOOR)
    for i, y in enumerate((800, 842, 892, 950)):
        cv.thick_line((0, y), (OUT, y), 4, FLOOR_D)
    for x in range(-200, 1200, 190):
        cv.thick_line((x, 768), (x - 90, OUT), 4, FLOOR_D)
    cv.fill_rect(0, 752, OUT, 18, C("#e9dcc3"))          # baseboard
    cv.thick_line((0, 752), (OUT, 752), 5, INK)
    # rug: concentric ovals
    cv.fill_ellipse(512, 892, 452, 118, RUG)
    cv.polyline(cv.ellipse_pts(512, 892, 452, 118), 7, INK, closed=True)
    cv.polyline(cv.ellipse_pts(512, 892, 402, 96), 6, RUG_RING, closed=True)
    cv.polyline(cv.ellipse_pts(512, 892, 330, 72), 5, RUG_RING, closed=True)


def crooked_frame(cv):
    """Framed portrait, knocked crooked by the 'incident'."""
    cx, cy, rot = 188, 158, math.radians(-9)
    ca, sa = math.cos(rot), math.sin(rot)

    def T(x, y):
        return (cx + x * ca - y * sa, cy + x * sa + y * ca)

    cv.fill_poly([T(-108, -84), T(108, -84), T(108, 84), T(-108, 84)],
                 FRAME_WOOD)
    cv.polyline([T(-108, -84), T(108, -84), T(108, 84), T(-108, 84)],
                7, INK, closed=True)
    cv.fill_poly([T(-88, -64), T(88, -64), T(88, 64), T(-88, 64)],
                 C("#f6ead0"))
    # tiny proud-dog silhouette portrait inside
    hx, hy = T(0, 6)
    cv.fill_ellipse(hx, hy, 34, 30, DOG_D)
    for sx in (-1, 1):
        ex, ey = T(sx * 36, 16)
        cv.fill_poly(cv.ellipse_pts(ex, ey, 13, 30, rot + sx * 0.25), DOG_EAR)
    mx, my = T(0, 24)
    cv.fill_ellipse(mx, my, 17, 12, CREAM)
    nx, ny = T(0, 17)
    cv.fill_ellipse(nx, ny, 7, 5, NOSE)
    for sx in (-1, 1):
        ex, ey = T(sx * 14, -4)
        cv.fill_ellipse(ex, ey, 4.5, 5.5, INK)
    bx, by = T(0, 52)                                     # little bone below
    cv.thick_line((bx - 20, by), (bx + 20, by), 9, C("#d8c9a8"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            cv.fill_ellipse(bx + sx * 22, by + sy * 7, 8, 8, C("#d8c9a8"))


def lamp(cv, rng):
    cv.thick_line((902, 368), (902, 700), 10, INK)
    cv.fill_ellipse(902, 706, 44, 12, INK)
    shade = [(850, 368), (954, 368), (931, 262), (873, 262)]
    cv.fill_poly(shade, LAMP_SHADE)
    cv.polyline(shade, 7, INK, closed=True)
    cv.thick_line((861, 334), (943, 334), 5, C("#d9ae55"))
    fluff(cv, 946, 262, 30, rng, puffs=6)                 # fluff on the shade


def sofa(cv, rng):
    cv.fill_ellipse(512, 806, 470, 46, C("#7d4f2c"))      # floor shadow
    # back frame
    cv.rounded_rect(96, 392, 832, 300, 46, SOFA_D)
    cv.stroke_rounded_rect(96, 392, 832, 300, 46, 8, INK)
    # back cushions
    cv.rounded_rect(150, 420, 320, 218, 34, SOFA)
    cv.stroke_rounded_rect(150, 420, 320, 218, 34, 7, INK)
    cv.rounded_rect(554, 420, 320, 218, 34, SOFA)
    cv.stroke_rounded_rect(554, 420, 320, 218, 34, 7, INK)
    # right cushion: intact, piped edge and one polite button dent --
    # the calm survivor next to the wreckage
    cv.stroke_rounded_rect(574, 440, 280, 178, 26, 5, SOFA_D)
    cv.fill_ellipse(798, 508, 12, 12, SOFA_D)
    cv.arc(798, 508, 28, 22, 0, 360, 4, SOFA_D)
    # left cushion: EXPLODED -- a big jagged torn hole that stays VISIBLE,
    # with stuffing spilling out of it rather than covering it up.
    hole = [(214, 478), (262, 458), (296, 496), (342, 470), (368, 518),
            (414, 526), (390, 570), (420, 600), (366, 612), (352, 646),
            (300, 620), (264, 648), (242, 600), (194, 594), (222, 550),
            (188, 522)]
    cv.fill_poly(hole, HOLE)
    cv.polyline(hole, 8, INK, closed=True)
    # tear cracks radiating from the hole across the cushion fabric
    for crack in ([(214, 478), (192, 460), (200, 442)],
                  [(414, 526), (438, 512), (434, 492)],
                  [(194, 594), (174, 612), (180, 628)],
                  [(366, 612), (384, 630), (380, 646)]):
        cv.polyline(crack, 5, SOFA_D)
    # torn fabric flaps peeling back, pale underside showing
    for flap in ([(214, 478), (262, 458), (240, 528)],
                 [(368, 518), (414, 526), (374, 574)],
                 [(300, 620), (352, 646), (310, 590)],
                 [(194, 594), (242, 600), (228, 542)]):
        cv.fill_poly(flap, C("#e8a37c"))
        cv.polyline(flap, 5, INK, closed=True)
    # a sprung spring poking out of the wreckage
    spring = [(330 + (24 if i % 2 else -8), 606 - i * 18) for i in range(6)]
    cv.polyline(spring, 6, C("#9aa4a8"))
    # stuffing: a mound low in the hole, puffs bursting over the rim --
    # the dark torn interior still reads clearly around them.
    fluff(cv, 296, 596, 60, rng, puffs=9)
    fluff(cv, 222, 452, 46, rng, puffs=7)
    fluff(cv, 402, 466, 42, rng, puffs=7)
    fluff(cv, 304, 510, 34, rng, puffs=6)
    # seat cushions
    cv.rounded_rect(150, 628, 348, 104, 30, SOFA_SEAT)
    cv.stroke_rounded_rect(150, 628, 348, 104, 30, 7, INK)
    cv.rounded_rect(526, 628, 348, 104, 30, SOFA_SEAT)
    cv.stroke_rounded_rect(526, 628, 348, 104, 30, 7, INK)
    fluff(cv, 232, 656, 46, rng, puffs=8)                 # fluff on the seat
    # arms
    for x in (78, 856):
        cv.rounded_rect(x, 516, 112, 268, 44, SOFA)
        cv.stroke_rounded_rect(x, 516, 112, 268, 44, 8, INK)
        cv.fill_ellipse(x + 56, 528, 52, 30, SOFA_L)
        cv.polyline(cv.ellipse_pts(x + 56, 528, 52, 30), 6, INK, closed=True)
    # base + legs
    cv.rounded_rect(120, 716, 784, 66, 20, SOFA_D)
    cv.stroke_rounded_rect(120, 716, 784, 66, 20, 7, INK)
    for x in (168, 856):
        cv.fill_poly([(x, 782), (x + 34, 782), (x + 26, 826), (x + 8, 826)],
                     FRAME_WOOD)
        cv.polyline([(x, 782), (x + 34, 782), (x + 26, 826), (x + 8, 826)],
                    5, INK, closed=True)


def dog(cv, rng):
    # tail sweeping out to the right, fluff stuck to the tip
    cv.curve([(668, 800), (792, 848), (884, 826), (916, 762)], 58, INK)
    cv.curve([(668, 800), (792, 848), (884, 826), (916, 762)], 44, DOG)
    cv.curve([(800, 842), (884, 826), (916, 762)], 30, CREAM)
    # haunches
    for sx in (-1, 1):
        cv.blob([(512 + sx * 96, 640), (512 + sx * 196, 690),
                 (512 + sx * 214, 806), (512 + sx * 168, 886),
                 (512 + sx * 70, 884)], DOG, INK, 8)
    # body: proud upright torso
    cv.blob([(414, 540), (452, 472), (572, 472), (614, 544),
             (640, 700), (612, 856), (512, 892), (414, 856),
             (386, 700)], DOG, INK, 8)
    # cream chest: soft rounded bib, only a few fur points at the bottom
    cv.blob([(512, 532), (572, 584), (584, 690), (548, 776), (528, 736),
             (512, 792), (496, 736), (476, 776), (440, 690), (452, 584)],
            CREAM, None)
    # a few short feathering strokes low on the haunches
    for sx in (-1, 1):
        for i in range(2):
            y = 796 + i * 38
            cv.curve([(512 + sx * 188, y), (512 + sx * 168, y + 14),
                      (512 + sx * 184, y + 28)], 5, DOG_D)
    # hind paws planted in front, toes up
    for sx in (-1, 1):
        px = 512 + sx * 178
        cv.fill_poly(cv.ellipse_pts(px, 902, 74, 40, sx * -0.12), CREAM)
        cv.polyline(cv.ellipse_pts(px, 902, 74, 40, sx * -0.12), 7, INK,
                    closed=True)
        for t in (-34, 0, 34):                            # toe separations
            cv.curve([(px + t, 884), (px + t * 1.06, 902),
                      (px + t * 1.1, 920)], 5, INK)
    # left foreleg crossed over the heart (the oath)
    cv.thick_line((420, 612), (492, 676), 74, INK)
    cv.thick_line((420, 612), (492, 676), 58, DOG)
    cv.fill_poly(cv.ellipse_pts(512, 686, 46, 36, -0.5), CREAM)
    cv.polyline(cv.ellipse_pts(512, 686, 46, 36, -0.5), 7, INK, closed=True)
    for t in (-18, 4, 24):
        cv.thick_line((512 + t, 660), (506 + t, 684), 5, INK)
    # right foreleg raised high: "who, me?"
    cv.polyline([(612, 606), (726, 540), (782, 428)], 78, INK)
    cv.polyline([(612, 606), (726, 540), (782, 428)], 62, DOG)
    cv.fill_poly(cv.ellipse_pts(790, 392, 52, 62, 0.18), CREAM)
    cv.polyline(cv.ellipse_pts(790, 392, 52, 62, 0.18), 7, INK, closed=True)
    for t in (-30, -10, 12, 32):                          # toe beans
        cv.fill_ellipse(790 + t, 348 - abs(t) * 0.35, 10, 13, PINK)
    cv.fill_ellipse(790, 402, 24, 19, PINK)               # main pad
    # collar + tag
    cv.arc(512, 520, 108, 62, 18, 162, 30, INK)
    cv.arc(512, 520, 108, 62, 18, 162, 20, COLLAR)
    cv.fill_ellipse(512, 592, 19, 19, GOLD_TAG)
    cv.polyline(cv.ellipse_pts(512, 592, 19, 19), 5, INK, closed=True)
    cv.fill_ellipse(512, 592, 6, 6, INK)

    # ---- head ----
    for sx in (-1, 1):                                    # long floppy ears
        cv.blob([(512 + sx * 108, 272), (512 + sx * 196, 300),
                 (512 + sx * 208, 452), (512 + sx * 158, 540),
                 (512 + sx * 104, 486), (512 + sx * 96, 356)],
                DOG_EAR, INK, 8)
        cv.blob([(512 + sx * 140, 330), (512 + sx * 176, 380),
                 (512 + sx * 168, 486), (512 + sx * 128, 452)],
                DOG_D, None)
        for i in range(2):                                # ear feathering
            x = 512 + sx * (150 + i * 26)
            cv.curve([(x, 400), (x + sx * 8, 452), (x - sx * 4, 500)],
                     5, C("#9c5c1c"))
    # head with cheek fur spikes
    head = [(512, 224), (596, 240), (656, 306), (640, 360), (676, 392),
            (634, 430), (646, 478), (580, 512), (512, 528), (444, 512),
            (378, 478), (390, 430), (348, 392), (384, 360), (368, 306),
            (428, 240)]
    cv.blob(head, DOG, INK, 8)
    # forehead blaze
    cv.blob([(512, 238), (556, 300), (548, 392), (512, 420), (476, 392),
             (468, 300)], C("#f6c26b"), None)
    # muzzle
    cv.fill_ellipse(512, 448, 96, 68, CREAM)
    cv.polyline(cv.ellipse_pts(512, 448, 96, 68), 6, INK, closed=True)
    # nose, with a guilty tuft of fluff stuck to it
    cv.blob([(466, 402), (512, 388), (558, 402), (544, 442), (512, 456),
             (480, 442)], NOSE, INK, 6)
    cv.fill_ellipse(492, 408, 16, 9, C("#8a6a55"))
    fluff(cv, 502, 388, 27, rng, puffs=5)                 # stuck ON the nose
    # smug serene smile, slightly to one side
    cv.curve([(512, 456), (512, 478), (540, 494), (576, 486)], 7, INK)
    cv.curve([(512, 478), (488, 492), (462, 486)], 7, INK)
    cv.arc(578, 472, 16, 14, 300, 80, 6, INK)             # smirk dimple
    for sx in (-1, 1):                                    # whisker dots
        for dx, dy in ((52, 452), (70, 466), (48, 474)):
            cv.fill_ellipse(512 + sx * dx, dy, 3.5, 3.5, DOG_D)
    # rosy cheeks
    for sx in (-1, 1):
        cv.fill_ellipse(512 + sx * 118, 438, 26, 16, C("#f0b27e"))
    # eyes: big, looking innocently up and AWAY from the wrecked cushion
    for sx in (-1, 1):
        ex = 512 + sx * 72
        cv.fill_ellipse(ex, 356, 34, 40, C("#ffffff"))
        cv.polyline(cv.ellipse_pts(ex, 356, 34, 40), 6, INK, closed=True)
        cv.fill_ellipse(ex + 17, 338, 17, 21, C("#5a3a1c"))   # iris, up-right
        cv.fill_ellipse(ex + 18, 339, 10, 13, NOSE)           # pupil
        cv.fill_ellipse(ex + 23, 330, 5.5, 5.5, C("#ffffff"))
        cv.fill_ellipse(ex + 11, 348, 3, 3, C("#ffffff"))
        cv.arc(ex, 350, 36, 42, 195, 345, 9, INK)              # upper lid
        # raised innocent eyebrows, high, arched and clearly visible
        cv.arc(ex, 312, 42, 28, 198, 342, 11, C("#8a5518"))
    # fluff tuft worn like a hat -- the evidence he cannot see
    fluff(cv, 512, 216, 54, rng, puffs=8)


def speech_bubble(cv):
    # tail first (under the bubble, over the room), pointing at the speaker
    cv.fill_poly([(650, 206), (600, 312), (714, 232)], C("#ffffff"))
    cv.polyline([(650, 206), (600, 312)], 7, INK)
    cv.polyline([(600, 312), (714, 232)], 7, INK)
    cv.rounded_rect(588, 28, 404, 216, 54, C("#ffffff"))
    cv.stroke_rounded_rect(588, 28, 404, 216, 54, 8, INK)
    # three big lines: the denial must read at a glance, even as a thumbnail
    draw_text(cv, "I NEVER", 790, 76, 8.4, INK)
    draw_text(cv, "TOUCHED", 790, 140, 8.4, INK)
    draw_text(cv, "IT!", 790, 204, 8.4, INK)


def render():
    rng = random.Random(20261216)
    cv = Canvas()
    room(cv)
    crooked_frame(cv)
    lamp(cv, rng)
    sofa(cv, rng)
    # fluff drifting in the air, everywhere the eye travels
    for x, y, r in ((120, 330, 40), (330, 300, 30), (452, 150, 26),
                    (952, 470, 36), (84, 640, 44),
                    (940, 640, 40), (368, 110, 22), (520, 84, 20)):
        fluff(cv, x, y, r, rng, puffs=6)
    dog(cv, rng)
    # fluff piles on the rug and floor, some over the paws
    for x, y, r in ((196, 872, 84), (820, 884, 78), (512, 952, 70),
                    (110, 790, 56), (918, 792, 60), (330, 946, 54),
                    (700, 950, 58), (512, 862, 44)):
        fluff(cv, x, y, r, rng, puffs=9)
    fluff(cv, 806, 826, 32, rng, puffs=6)                 # stuck to the tail
    # two proud sparkles: he is *radiant* with innocence
    for cx, cy, r in ((330, 210, 26), (876, 448, 20)):
        star = [(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
                (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
                (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
                (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)]
        cv.fill_poly(star, C("#ffe9a8"))
        cv.polyline(star, 4, INK, closed=True)
    speech_bubble(cv)
    return cv


# --------------------------------------------------------------------------
# Downscale 2x (box filter = anti-aliasing) and encode PNG by hand.
# --------------------------------------------------------------------------

def downscale(cv):
    src = cv.px
    out = bytearray(OUT * OUT * 3)
    row = W * 3
    for y in range(OUT):
        s0 = (2 * y) * row
        s1 = s0 + row
        o = y * OUT * 3
        for x in range(OUT):
            i = s0 + x * 6
            j = s1 + x * 6
            out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3] + 2) >> 2
            out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1]
                          + src[j + 4] + 2) >> 2
            out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2]
                          + src[j + 5] + 2) >> 2
            o += 3
    return out


def png_bytes(rgb):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)                                     # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    data = png_bytes(downscale(render()))
    path = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
    except OSError:
        path = os.path.join(os.getcwd(), "entry.png")
        with open(path, "wb") as fh:
            fh.write(data)
    print("wrote %s (%d bytes, %dx%d)" % (path, len(data), OUT, OUT))


if __name__ == "__main__":
    main()
