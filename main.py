#!/usr/bin/env python3
"""Sleepy owl barista pouring a hilariously crooked latte heart.

Pure-stdlib deterministic renderer. Draws at 2x and box-downsamples to
1024x1024 for clean anti-aliased edges. No external assets or APIs.

Usage:
    python3 main.py              -> writes /output/entry.png (variant D)
    python3 main.py OUT [VAR]    -> writes OUT using variant A/B/C/D/E
"""
import math
import os
import struct
import sys
import zlib

SS = 2                 # supersampling factor
W = H = 1024 * SS      # internal canvas

# ---------- palette ----------
CREAM_BG_TOP = (250, 231, 199)
CREAM_BG_BOT = (243, 205, 163)
WINDOW_GLASS = (255, 243, 205)
SUN = (250, 190, 84)
HILL = (168, 196, 152)
TEAL = (24, 128, 134)
TEAL_DARK = (16, 96, 104)
TEAL_LIGHT = (52, 158, 160)
TABLE = (183, 124, 78)
TABLE_DARK = (152, 96, 58)
OWL = (146, 92, 58)
OWL_DARK = (112, 66, 40)
OWL_DEEP = (88, 50, 30)
FACE = (255, 240, 214)
BELLY = (252, 232, 196)
BEAK = (242, 140, 44)
BLUSH = (246, 158, 138)
COFFEE = (94, 52, 30)
COFFEE_DARK = (70, 36, 20)
FOAM = (255, 248, 230)
FOAM_SHADE = (243, 222, 186)
PITCHER = (178, 198, 210)
PITCHER_DARK = (132, 156, 172)
INK = (62, 36, 24)
WHITE = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def set_row_span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        r, g, b = color
        base = y * W * 3
        if alpha >= 1.0:
            seg = bytes((r, g, b)) * (x1 - x0 + 1)
            self.px[base + x0 * 3: base + (x1 + 1) * 3] = seg
        else:
            ia = 1.0 - alpha
            for x in range(x0, x1 + 1):
                i = base + x * 3
                self.px[i] = int(self.px[i] * ia + r * alpha)
                self.px[i + 1] = int(self.px[i + 1] * ia + g * alpha)
                self.px[i + 2] = int(self.px[i + 2] * ia + b * alpha)

    def fill_poly(self, pts, color, alpha=1.0):
        """Scanline polygon fill. pts in internal (supersampled) coords."""
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(H - 1, int(math.ceil(max(ys))))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    t = (yc - yy1) / (yy2 - yy1)
                    nodes.append(x1 + t * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.set_row_span(y, nodes[i], nodes[i + 1], color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        y0 = max(0, int(cy - ry))
        y1 = min(H - 1, int(cy + ry))
        for y in range(y0, y1 + 1):
            t = (y + 0.5 - cy) / ry
            if abs(t) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self.set_row_span(y, cx - dx, cx + dx, color, alpha)

    def disc(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def stroke_path(self, pts, width, color, alpha=1.0, closed=False):
        """Thick polyline with round joints (stamped discs)."""
        r = width / 2.0
        seq = list(pts) + ([pts[0]] if closed else [])
        for i in range(len(seq) - 1):
            x1, y1 = seq[i]
            x2, y2 = seq[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / max(2.0, r * 0.45)))
            for s in range(steps + 1):
                t = s / steps
                self.disc(x1 + t * (x2 - x1), y1 + t * (y2 - y1), r, color, alpha)


def P(x, y):
    return (x * SS, y * SS)


def PTS(seq):
    return [P(x, y) for x, y in seq]


def bez(p0, p1, p2, p3, n=28):
    out = []
    for i in range(n + 1):
        t = i / n
        mt = 1.0 - t
        x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
             + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
        y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
             + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
        out.append((x, y))
    return out


def arc(cx, cy, rx, ry, a0, a1, n=40):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
             cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def shape(cv, pts1024, fill, outline=INK, ow=7.0, alpha=1.0):
    """Filled shape with a consistent dark outline (coords in 1024 space)."""
    pts = PTS(pts1024)
    if outline is not None:
        cv.stroke_path(pts, ow * SS, outline, alpha, closed=True)
    cv.fill_poly(pts, fill, alpha)


def line(cv, pts1024, width, color, alpha=1.0, closed=False):
    cv.stroke_path(PTS(pts1024), width * SS, color, alpha, closed)


def ell(cv, cx, cy, rx, ry, fill, outline=None, ow=7.0, alpha=1.0):
    if outline is not None:
        cv.ellipse(cx * SS, cy * SS, (rx + ow / 2) * SS, (ry + ow / 2) * SS,
                   outline, alpha)
    cv.ellipse(cx * SS, cy * SS, rx * SS, ry * SS, fill, alpha)


# ---------------------------------------------------------------- scene parts

def background(cv):
    for y in range(H):
        t = y / H
        col = tuple(int(CREAM_BG_TOP[i] + (CREAM_BG_BOT[i] - CREAM_BG_TOP[i]) * t)
                    for i in range(3))
        cv.set_row_span(y, 0, W - 1, col)
    # soft morning light blobs
    ell(cv, 180, 150, 300, 190, (255, 240, 210), alpha=0.35)
    ell(cv, 880, 620, 280, 240, (255, 238, 205), alpha=0.25)
    # arched window, upper right
    wx, wy, ww, wh = 648, 78, 300, 372
    arch = arc(wx + ww / 2, wy + ww / 2, ww / 2, ww / 2, math.pi, 2 * math.pi)
    win = arch + [(wx + ww, wy + wh), (wx, wy + wh)]
    shape(cv, win, WINDOW_GLASS, outline=TEAL_DARK, ow=13)
    # hills + sun inside (clipped roughly by drawing before frame bars)
    hill = [(wx + 8, wy + wh - 6), (wx + 8, wy + 268), (wx + 110, wy + 208),
            (wx + 205, wy + 262), (wx + ww - 8, wy + 228), (wx + ww - 8, wy + wh - 6)]
    shape(cv, hill, HILL, outline=None)
    ell(cv, wx + 208, wy + 128, 52, 52, SUN, outline=(232, 158, 52), ow=5)
    ell(cv, wx + 208, wy + 128, 74, 74, SUN, alpha=0.18)
    # window bars
    line(cv, [(wx + ww / 2, wy + 6), (wx + ww / 2, wy + wh)], 11, TEAL_DARK)
    line(cv, [(wx + 4, wy + 196), (wx + ww - 4, wy + 196)], 11, TEAL_DARK)
    # sill
    shape(cv, [(wx - 16, wy + wh), (wx + ww + 16, wy + wh),
               (wx + ww + 8, wy + wh + 22), (wx - 8, wy + wh + 22)],
          TABLE, outline=INK, ow=6)
    # tiny shelf with cups, upper left
    line(cv, [(52, 128), (238, 128)], 12, TABLE_DARK)
    for i, col in enumerate([(206, 96, 78), TEAL, (240, 178, 80)]):
        cx = 92 + i * 58
        shape(cv, [(cx - 20, 88), (cx + 20, 88), (cx + 15, 124), (cx - 15, 124)],
              col, outline=INK, ow=5)
        ell(cv, cx, 88, 20, 6, COFFEE_DARK)
    # hanging plant
    line(cv, [(286, 0), (286, 66)], 5, OWL_DEEP)
    shape(cv, [(252, 66), (320, 66), (306, 102), (266, 102)], (198, 110, 76),
          outline=INK, ow=5)
    for dx, dy, r in [(-26, 96, 20), (0, 108, 23), (26, 96, 20), (-12, 124, 17),
                      (14, 126, 17)]:
        ell(cv, 286 + dx, dy, r, r, (116, 172, 106), outline=(84, 138, 78), ow=4)
    # sparkle dots
    for x, y, r in [(120, 250, 7), (420, 130, 6), (540, 240, 5), (90, 430, 6),
                    (960, 540, 6)]:
        ell(cv, x, y, r, r, WHITE, alpha=0.75)
    # table (top edge meets the owl's feet)
    shape(cv, [(-10, 796), (1034, 796), (1034, 1034), (-10, 1034)],
          TABLE, outline=None)
    line(cv, [(-10, 796), (1034, 796)], 8, INK)
    line(cv, [(-10, 884), (1034, 870)], 4, TABLE_DARK, alpha=0.7)
    line(cv, [(-10, 956), (1034, 946)], 4, TABLE_DARK, alpha=0.55)


def messy_heart_points():
    """Much messier heart, still unmistakably a heart: one huge swollen
    lobe, one runt lobe sagging far to the side and down, a deep V notch,
    and the tip bent sideways like a banana so it flops over the rim."""
    segs = []
    notch = (4, 4)                        # deep V, far below the big lobe
    # huge swollen left lobe, bulging wide (not so tall it hides
    # behind the pitcher)
    segs += bez(notch, (-48, -110), (-158, -124), (-182, -38))
    segs += bez((-182, -38), (-192, 38), (-122, 96), (-50, 108))
    # banana tip: sweeps far right, ending in a clear sideways point
    segs += bez((-50, 108), (20, 126), (104, 118), (162, 70))
    # underside of the tip curling back in to a pinched waist
    segs += bez((162, 70), (132, 48), (114, 24), (108, 2))
    # runt right lobe: a small round bump, low and drooping sideways,
    # clearly separated from the waist below it
    segs += bez((108, 2), (148, -8), (152, -52), (110, -68))
    segs += bez((110, -68), (72, -78), (30, -42), notch)
    return segs


def crooked_heart_points(flip=1, messy=False):
    """Heart outline in local coords (y down). Deliberately lopsided:
    one lobe swollen, the other small and drooping, tip bent sideways."""
    if messy:
        segs = messy_heart_points()
        if flip < 0:
            segs = [(-x, y) for x, y in segs]
        return segs
    segs = []
    notch = (0, -26)
    # swollen left lobe
    segs += bez(notch, (-52, -112), (-150, -116), (-160, -34))
    segs += bez((-160, -34), (-166, 30), (-108, 88), (-40, 124))
    # bent tip sweeping to the right like a banana
    segs += bez((-40, 124), (4, 148), (50, 160), (88, 150))
    # right flank rising steeply (tip points sideways, not down)
    segs += bez((88, 150), (120, 102), (130, 48), (124, -2))
    # small droopy right lobe: round and readable, but clearly the runt
    segs += bez((124, -2), (122, -52), (92, -80), (54, -70))
    # sharp V notch so "heart" registers in one glance
    segs += bez((54, -70), (30, -62), (12, -46), notch)
    if flip < 0:
        segs = [(-x, y) for x, y in segs]
    return segs


def place(pts, cx, cy, scale, tilt_deg):
    a = math.radians(tilt_deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + (x * ca - y * sa) * scale, cy + (x * sa + y * ca) * scale)
            for x, y in pts]


def draw_heart(cv, cx, cy, scale, tilt, flip=1, messy=False):
    local = crooked_heart_points(flip, messy=messy)
    pts = place(local, cx, cy, scale, tilt)
    # warm tan rim so the foam pops off the dark coffee
    line(cv, pts, 13, (196, 138, 84), closed=True)
    shape(cv, pts, FOAM, outline=None)
    if messy:
        # two small foam lumps fused into the swollen lobe's edge, so it
        # looks poured by a sleepy owl -- kept tight to the outline so
        # they never read as detached bubbles
        for lx, ly, r in [(-176, -52, 16), (-150, 52, 14)]:
            bx, by = place([(flip * lx, ly)], cx, cy, scale, tilt)[0]
            ell(cv, bx, by, r * scale, r * 0.82 * scale, FOAM)
    # inner echo line, smaller and offset, sells the foam-art feel
    inner = place(local, cx - 4 * flip, cy + 2, scale * 0.78, tilt)
    line(cv, inner, 5, FOAM_SHADE, alpha=0.9, closed=True)
    # glossy highlight on the swollen lobe
    hx = cx - 92 * scale * flip
    hy = cy - 52 * scale
    ell(cv, hx, hy, 34 * scale, 18 * scale, WHITE, alpha=0.55)
    return pts


def draw_mug(cv, cx, cy, w, heart_tilt, heart_flip, drip_side=1, heart_dx=0,
             messy=False):
    """Big teal mug; cy is the centre of the latte surface ellipse."""
    rim_rx, rim_ry = w / 2, w * 0.185
    body_h = w * 0.62
    # saucer
    ell(cv, cx, cy + body_h + 26, rim_rx * 1.12, 34, (252, 238, 210),
        outline=INK, ow=6)
    ell(cv, cx, cy + body_h + 22, rim_rx * 0.82, 22, (240, 216, 178))
    # handle (kept tight so it never clips the frame edge)
    handle = arc(cx + rim_rx + 26, cy + body_h * 0.42, 52, 78,
                 -math.pi * 0.52, math.pi * 0.52)
    line(cv, handle, 34, INK)
    line(cv, handle, 22, TEAL)
    # body
    body = (bez((cx - rim_rx, cy), (cx - rim_rx + 6, cy + body_h * 0.62),
                (cx - rim_rx * 0.72, cy + body_h), (cx - rim_rx * 0.42, cy + body_h))
            + [(cx + rim_rx * 0.42, cy + body_h)]
            + bez((cx + rim_rx * 0.42, cy + body_h), (cx + rim_rx * 0.72, cy + body_h),
                  (cx + rim_rx - 6, cy + body_h * 0.62), (cx + rim_rx, cy)))
    shape(cv, body, TEAL, outline=INK, ow=8)
    # side shading + highlight stripe
    shade = [(cx + rim_rx * 0.55, cy + 26), (cx + rim_rx - 14, cy + 10),
             (cx + rim_rx * 0.78, cy + body_h - 16), (cx + rim_rx * 0.45, cy + body_h - 8)]
    shape(cv, shade, TEAL_DARK, outline=None, alpha=0.55)
    stripe = [(cx - rim_rx * 0.78, cy + 34), (cx - rim_rx * 0.6, cy + 34),
              (cx - rim_rx * 0.52, cy + body_h - 30), (cx - rim_rx * 0.66, cy + body_h - 30)]
    shape(cv, stripe, TEAL_LIGHT, outline=None, alpha=0.8)
    # polka dots
    for i in range(5):
        ell(cv, cx - rim_rx * 0.52 + i * rim_rx * 0.26, cy + body_h * 0.72,
            11, 11, (255, 244, 214))
    # rim + coffee surface (wide ellipse, only mildly squashed)
    ell(cv, cx, cy, rim_rx, rim_ry, (255, 244, 220), outline=INK, ow=8)
    ell(cv, cx, cy, rim_rx * 0.9, rim_ry * 0.82, COFFEE)
    ell(cv, cx - rim_rx * 0.3, cy - rim_ry * 0.25, rim_rx * 0.42, rim_ry * 0.34,
        COFFEE_DARK, alpha=0.5)
    # foam splashes on the coffee
    for dx, dy, r in [(-0.78, 0.3, 9), (0.8, -0.15, 8), (0.62, 0.5, 6),
                      (-0.55, -0.55, 6)]:
        ell(cv, cx + dx * rim_rx, cy + dy * rim_ry, r, r * 0.7, FOAM)
    # THE HEART: drawn nearly frontal (cheated perspective) so the crooked
    # shape reads instantly; it overflows the rim a little, like real foam.
    hs = w / 430.0
    if messy:
        draw_heart(cv, cx - 6 + heart_dx, cy - 38 * hs, hs * 0.94,
                   heart_tilt, heart_flip, messy=True)
    else:
        draw_heart(cv, cx - 6 + heart_dx, cy - 34 * hs, hs, heart_tilt,
                   heart_flip)
    # foam drip spilling over the front rim
    dx = cx + drip_side * rim_rx * 0.62
    if messy:
        # big lazy drip hanging far down the mug wall, wavy and uneven,
        # with a fat blob at the end that is about to fall
        drip = (bez((dx - 27, cy + rim_ry * 0.4), (dx - 34, cy + 92),
                    (dx - 8, cy + 128), (dx - 14, cy + 168))
                + bez((dx - 14, cy + 168), (dx - 16, cy + 198),
                      (dx + 22, cy + 198), (dx + 20, cy + 164))
                + bez((dx + 20, cy + 164), (dx + 30, cy + 110),
                      (dx + 30, cy + 70), (dx + 26, cy + rim_ry * 0.38)))
        shape(cv, drip, FOAM, outline=(196, 138, 84), ow=5)
        ell(cv, dx + 2, cy + rim_ry * 0.42, 38, 18, FOAM)
        ell(cv, dx + 3, cy + 182, 19, 17, FOAM)
        # escaped splashes: one on the mug wall, one on the table
        ell(cv, dx - 62, cy + 150, 11, 9, FOAM, outline=(196, 138, 84), ow=4)
        ell(cv, dx + 58, cy + 122, 8, 7, FOAM, outline=(196, 138, 84), ow=4)
        ell(cv, dx - 30, cy + body_h + 44, 16, 7, FOAM,
            outline=(196, 138, 84), ow=4)
    else:
        drip = (bez((dx - 22, cy + rim_ry * 0.55), (dx - 24, cy + 74),
                    (dx - 12, cy + 100), (dx, cy + 108))
                + bez((dx, cy + 108), (dx + 16, cy + 98), (dx + 24, cy + 70),
                      (dx + 22, cy + rim_ry * 0.5)))
        shape(cv, drip, FOAM, outline=(196, 138, 84), ow=5)
        ell(cv, dx, cy + rim_ry * 0.52, 30, 15, FOAM)
    # steam curls: soft, thin, lazy
    for sx, ph in [(cx + rim_rx * 0.55, 0.0), (cx + rim_rx * 0.82, 1.6)]:
        pts = [(sx + 26 * math.sin(ph + t * 3.4), cy - 78 - t * 138)
               for t in [i / 22 for i in range(23)]]
        line(cv, pts, 10, WHITE, alpha=0.38)


def draw_pitcher(cv, cx, cy, s=1.0):
    """Milk pitcher tilted toward the mug; returns spout tip (1024 coords)."""
    body = [(cx - 62 * s, cy - 52 * s), (cx + 58 * s, cy - 66 * s),
            (cx + 44 * s, cy + 66 * s), (cx - 44 * s, cy + 74 * s)]
    # handle
    handle = arc(cx - 66 * s, cy + 2 * s, 30 * s, 42 * s,
                 math.pi * 0.45, math.pi * 1.55)
    line(cv, handle, 15 * s, INK)
    line(cv, handle, 9 * s, PITCHER_DARK)
    shape(cv, body, PITCHER, outline=INK, ow=7)
    shade = [(cx + 16 * s, cy - 60 * s), (cx + 58 * s, cy - 66 * s),
             (cx + 44 * s, cy + 66 * s), (cx + 8 * s, cy + 70 * s)]
    shape(cv, shade, PITCHER_DARK, outline=None, alpha=0.65)
    # spout
    spout = [(cx + 52 * s, cy - 64 * s), (cx + 104 * s, cy - 40 * s),
             (cx + 58 * s, cy - 18 * s)]
    shape(cv, spout, PITCHER, outline=INK, ow=6)
    # milk surface
    ell(cv, cx - 2 * s, cy - 58 * s, 60 * s, 17 * s, WHITE, outline=INK, ow=6)
    return (cx + 100 * s, cy - 38 * s)


def draw_owl(cv, cx, cy, s, lid=0.68, chunky_ruffles=False):
    """Big lovable drowsy owl. (cx, cy) = head centre, s = scale.
    Returns the wingtip position that holds the pitcher."""
    def X(dx):
        return cx + dx * s

    def Y(dy):
        return cy + dy * s

    # tail feathers peeking at lower left
    for ang in (-0.5, -0.15, 0.2):
        tip = (X(-196) + 60 * s * math.sin(ang), Y(330) + 46 * s * math.cos(ang))
        shape(cv, [(X(-168), Y(268)), tip, (X(-118), Y(300))], OWL_DARK,
              outline=INK, ow=6)
    # body
    body = (bez((X(-178), Y(120)), (X(-196), Y(300)), (X(-120), Y(408)),
                (X(0), Y(412)))
            + bez((X(0), Y(412)), (X(120), Y(408)), (X(196), Y(300)),
                  (X(178), Y(120)))
            + bez((X(178), Y(120)), (X(120), Y(40)), (X(-120), Y(40)),
                  (X(-178), Y(120))))
    shape(cv, body, OWL, outline=INK, ow=8)
    # ear tufts: short and blunt so they read owl, not cat
    for side in (-1, 1):
        tuft = [(X(side * 122), Y(-122)), (X(side * 188), Y(-216)),
                (X(side * 198), Y(-92)), (X(side * 148), Y(-68))]
        shape(cv, tuft, OWL, outline=INK, ow=7)
        inner = [(X(side * 146), Y(-112)), (X(side * 178), Y(-182)),
                 (X(side * 184), Y(-100))]
        shape(cv, inner, OWL_DARK, outline=None)
    # head
    ell(cv, cx, cy, 196 * s, 178 * s, OWL, outline=INK, ow=8)
    # ruffled stray feathers around the head
    ruffles = [(-186, -36, -216, -50), (-176, 44, -210, 54), (-140, 126, -168, 150),
               (186, -26, 214, -36), (180, 58, 212, 70), (-70, -166, -82, -196),
               (36, -174, 32, -204), (110, -148, 126, -176)]
    if chunky_ruffles:
        # soft rounded feather tufts drooping at sleepy angles (bed-head):
        # short, wide, round-tipped so they read as ruffled feathers,
        # never as spikes. A couple flop sideways on top.
        tufts = [(-182, -58, -226, -48), (-192, 22, -238, 52),
                 (-176, 96, -214, 134), (186, -42, 228, -34),
                 (190, 48, 232, 78), (-104, -152, -146, -178),
                 (-24, -174, -62, -200), (58, -168, 30, -204),
                 (128, -134, 164, -156)]
        for x1, y1, x2, y2 in tufts:
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy) or 1.0
            pxn, pyn = -dy / ln, dx / ln          # perpendicular
            wid = 19.0
            b1 = (x1 + pxn * wid, y1 + pyn * wid)
            b2 = (x1 - pxn * wid, y1 - pyn * wid)
            m1 = (x1 + dx * 0.62 + pxn * wid * 0.95,
                  y1 + dy * 0.62 + pyn * wid * 0.95)
            m2 = (x1 + dx * 0.62 - pxn * wid * 0.95,
                  y1 + dy * 0.62 - pyn * wid * 0.95)
            leaf_local = (bez(b1, m1, (x2 + pxn * 9, y2 + pyn * 9), (x2, y2))
                          + bez((x2, y2), (x2 - pxn * 9, y2 - pyn * 9), m2, b2))
            leaf = [(X(x), Y(y)) for x, y in leaf_local]
            shape(cv, leaf, OWL, outline=INK, ow=5)
            shaft = bez((x1, y1), (x1 + dx * 0.3, y1 + dy * 0.3 + 5),
                        (x1 + dx * 0.55, y1 + dy * 0.55 + 7),
                        (x1 + dx * 0.72, y1 + dy * 0.72 + 6))
            line(cv, [(X(x), Y(y)) for x, y in shaft], 3.5 * s,
                 (205, 152, 104), alpha=0.65)
    else:
        for x1, y1, x2, y2 in ruffles:
            mid = ((X(x1) + X(x2)) / 2 + 10 * s, (Y(y1) + Y(y2)) / 2)
            shape(cv, [(X(x1), Y(y1)), (X(x2), Y(y2)), mid], OWL_DARK,
                  outline=INK, ow=5)
    # cream face mask (two lobes + chin)
    ell(cv, X(-72), Y(6), 96 * s, 108 * s, FACE)
    ell(cv, X(72), Y(6), 96 * s, 108 * s, FACE)
    chin = bez((X(-140), Y(52)), (X(-90), Y(158)), (X(90), Y(158)), (X(140), Y(52)))
    shape(cv, chin + [(X(60), Y(96)), (X(-60), Y(96))], FACE, outline=None)
    ell(cv, X(-72), Y(6), 96 * s, 108 * s, FACE)
    ell(cv, X(72), Y(6), 96 * s, 108 * s, FACE)
    # gentle raised brows (soft arcs, NOT angled = sleepy, not angry)
    for side in (-1, 1):
        brow = arc(X(side * 74), Y(-58), 52 * s, 30 * s,
                   math.pi * 1.12, math.pi * 1.88)
        line(cv, brow, 8 * s, OWL_DEEP)
    # --- half-shut sleepy eye (left): heavy soft lid, pupil peeking low ---
    ex, ey, erx, ery = X(-74), Y(8), 47 * s, 56 * s
    ell(cv, ex, ey, erx, ery, WHITE, outline=INK, ow=6)
    ell(cv, ex + 6 * s, ey + 34 * s, 19 * s, 21 * s, (46, 28, 20))
    ell(cv, ex + 12 * s, ey + 26 * s, 6 * s, 6 * s, WHITE)
    lid_y = ey - ery + 2 * ery * lid
    lid_pts = (arc(ex, ey, erx + 3 * s, ery + 3 * s, math.pi, 2 * math.pi)
               + bez((ex + erx + 3 * s, ey), (ex + erx * 0.4, lid_y + 26 * s),
                     (ex - erx * 0.4, lid_y + 26 * s), (ex - erx - 3 * s, ey)))
    shape(cv, lid_pts, (176, 122, 80), outline=None)
    lid_edge = bez((ex - erx - 2 * s, ey - 2 * s), (ex - erx * 0.4, lid_y + 24 * s),
                   (ex + erx * 0.4, lid_y + 24 * s), (ex + erx + 2 * s, ey - 2 * s))
    line(cv, lid_edge, 7 * s, INK)
    # droopy lashes under the lid edge
    for t in (0.22, 0.5, 0.78):
        lx = ex - erx + 2 * erx * t
        ly = lid_y + 18 * s + 8 * s * math.sin(t * math.pi)
        line(cv, [(lx, ly), (lx - 2 * s, ly + 11 * s)], 5 * s, INK)
    # --- wide earnest eye (right), gaze toward the heart ---
    ex2, ey2 = X(76), Y(2)
    ell(cv, ex2, ey2, 50 * s, 60 * s, WHITE, outline=INK, ow=6)
    ell(cv, ex2 + 16 * s, ey2 + 16 * s, 26 * s, 30 * s, (46, 28, 20))
    ell(cv, ex2 + 26 * s, ey2 + 4 * s, 10 * s, 10 * s, WHITE)
    ell(cv, ex2 + 6 * s, ey2 + 30 * s, 5 * s, 5 * s, WHITE)
    # beak: small orange diamond, slightly open with effort
    beak = [(X(-26), Y(66)), (X(26), Y(66)), (X(0), Y(104))]
    shape(cv, beak, BEAK, outline=INK, ow=6)
    line(cv, [(X(-26), Y(66)), (X(26), Y(66))], 5 * s, (196, 104, 30))
    # blush
    ell(cv, X(-128), Y(84), 34 * s, 19 * s, BLUSH, alpha=0.75)
    ell(cv, X(130), Y(84), 34 * s, 19 * s, BLUSH, alpha=0.75)
    # belly patch under apron edges
    ell(cv, cx, Y(330), 118 * s, 96 * s, BELLY)
    # apron: bib + skirt, teal with straps, pocket and spoon
    for side in (-1, 1):
        line(cv, [(X(side * 66), Y(150)), (X(side * 92), Y(196))], 17 * s, TEAL_DARK)
    apron = [(X(-104), Y(196)), (X(104), Y(196)), (X(140), Y(398)),
             (X(-140), Y(398))]
    shape(cv, apron, TEAL, outline=INK, ow=8)
    shade = [(X(40), Y(196)), (X(104), Y(196)), (X(140), Y(398)), (X(72), Y(398))]
    shape(cv, shade, TEAL_DARK, outline=None, alpha=0.5)
    line(cv, [(X(-104), Y(196)), (X(104), Y(196))], 7 * s, INK)
    line(cv, [(X(-128), Y(378)), (X(128), Y(378))], 4 * s, TEAL_LIGHT, alpha=0.8)
    ell(cv, cx, Y(214), 11 * s, 11 * s, (250, 214, 130), outline=INK, ow=4)
    # pocket
    pocket = [(X(-52), Y(300)), (X(52), Y(300)), (X(44), Y(382)), (X(-44), Y(382))]
    shape(cv, pocket, TEAL_DARK, outline=INK, ow=6)
    arc_pts = arc(cx, Y(318), 34 * s, 16 * s, 0.15 * math.pi, 0.85 * math.pi)
    line(cv, arc_pts, 5 * s, TEAL_LIGHT)
    # spoon poking out of the pocket
    line(cv, [(X(38), Y(306)), (X(74), Y(238))], 9 * s, PITCHER_DARK)
    ell(cv, X(80), Y(226), 17 * s, 23 * s, PITCHER, outline=INK, ow=5)
    ell(cv, X(74), Y(218), 6 * s, 9 * s, WHITE, alpha=0.8)
    # one stray feather stuck on the apron
    feather = bez((X(-88), Y(268)), (X(-66), Y(244)), (X(-44), Y(252)),
                  (X(-40), Y(276))) + bez((X(-40), Y(276)), (X(-62), Y(288)),
                                          (X(-84), Y(286)), (X(-88), Y(268)))
    shape(cv, feather, (250, 238, 214), outline=(196, 160, 110), ow=4)
    line(cv, [(X(-86), Y(270)), (X(-44), Y(272))], 3.5 * s, (196, 160, 110))
    # resting left wing over the apron side
    wing = (bez((X(-150), Y(168)), (X(-206), Y(240)), (X(-196), Y(360)),
                (X(-138), Y(392)))
            + bez((X(-138), Y(392)), (X(-104), Y(330)), (X(-102), Y(230)),
                  (X(-116), Y(176))))
    shape(cv, wing, OWL_DARK, outline=INK, ow=7)
    for dy in (258, 306, 350):
        pts = arc(X(-152), Y(dy - 26), 34 * s, 26 * s, 0.2 * math.pi, 0.8 * math.pi)
        line(cv, pts, 5 * s, OWL_DEEP, alpha=0.8)
    # feet on the table
    for side in (-1, 1):
        for toe in (-1, 0, 1):
            ell(cv, X(side * 74 + toe * 26), Y(424), 17 * s, 14 * s, BEAK,
                outline=INK, ow=5)
    # reaching right wing (drawn last, holds the pitcher)
    reach = (bez((X(128), Y(190)), (X(226), Y(196)), (X(286), Y(168)),
                 (X(308), Y(128)))
             + bez((X(308), Y(128)), (X(262), Y(226)), (X(196), Y(262)),
                   (X(140), Y(258))))
    shape(cv, reach, OWL_DARK, outline=INK, ow=7)
    return (X(300), Y(140))


def render(variant="A"):
    cv = Canvas()
    background(cv)
    if variant == "A":
        # hero balance: big owl left, big mug right, heart tilted left-down
        ell(cv, 330, 820, 230, 24, (120, 74, 44), alpha=0.35)
        ell(cv, 692, 934, 260, 30, (120, 74, 44), alpha=0.35)
        draw_mug(cv, 688, 646, 472, heart_tilt=-13, heart_flip=1, heart_dx=20)
        hand = draw_owl(cv, 318, 368, 1.0, lid=0.68)
        spout = draw_pitcher(cv, 604, 478, 1.0)
        # wing fingers gripping the pitcher handle side
        for i in range(3):
            ell(cv, 540 + i * 4, 494 + i * 20, 22, 15, OWL_DARK, outline=INK, ow=5)
        # milk stream arcing down onto the heart
        stream = bez(spout, (spout[0] + 58, spout[1] + 30), (688, 526), (678, 590))
        line(cv, stream, 12, WHITE)
        ell(cv, 678, 596, 20, 10, WHITE)
        for dx, dy in [(-26, -8), (24, -14), (6, -26)]:
            ell(cv, 678 + dx, 590 + dy, 6, 6, WHITE)
    elif variant == "B":
        # owl even bigger / closer, mug lower-right, heart flipped + steeper
        ell(cv, 310, 824, 250, 26, (120, 74, 44), alpha=0.35)
        ell(cv, 712, 946, 244, 28, (120, 74, 44), alpha=0.35)
        draw_mug(cv, 704, 672, 446, heart_tilt=13, heart_flip=-1, drip_side=-1)
        hand = draw_owl(cv, 300, 340, 1.09, lid=0.74)
        spout = draw_pitcher(cv, 626, 452, 0.95)
        for i in range(3):
            ell(cv, 564 + i * 4, 470 + i * 19, 21, 14, OWL_DARK, outline=INK, ow=5)
        stream = bez(spout, (spout[0] + 58, spout[1] + 34), (712, 540), (702, 608))
        line(cv, stream, 12, WHITE)
        ell(cv, 702, 614, 19, 10, WHITE)
        for dx, dy in [(-24, -10), (22, -16)]:
            ell(cv, 702 + dx, 608 + dy, 6, 6, WHITE)
    elif variant in ("D", "E"):
        # variant B staging (big owl) + messy crooked heart + chunky ruffles.
        # D: swollen lobe high-left, runt droops right, banana tip + big drip
        #    spill over the front-right rim, steep diagonal tilt.
        # E: mirror gag -- swollen lobe high-right, tip/drip spill left.
        ell(cv, 310, 824, 250, 26, (120, 74, 44), alpha=0.35)
        ell(cv, 712, 946, 244, 28, (120, 74, 44), alpha=0.35)
        if variant == "D":
            # drip on the opposite side from the banana tip, so the tip
            # point stays distinct against the coffee and rim
            draw_mug(cv, 704, 672, 446, heart_tilt=17, heart_flip=1,
                     drip_side=-1, heart_dx=28, messy=True)
        else:
            draw_mug(cv, 704, 672, 446, heart_tilt=-17, heart_flip=-1,
                     drip_side=1, heart_dx=-28, messy=True)
        hand = draw_owl(cv, 300, 340, 1.09, lid=0.72, chunky_ruffles=True)
        # pitcher held a touch higher so the swollen lobe's peak is not
        # hidden behind it
        spout = draw_pitcher(cv, 626, 436, 0.95)
        for i in range(3):
            ell(cv, 564 + i * 4, 454 + i * 19, 21, 14, OWL_DARK, outline=INK, ow=5)
        # milk stream lands right in the deep notch of the crooked heart
        land = (724, 620) if variant == "D" else (688, 620)
        stream = bez(spout, (spout[0] + 58, spout[1] + 34),
                     (land[0] - 6, 540), land)
        line(cv, stream, 12, WHITE)
        ell(cv, land[0], land[1] + 6, 19, 10, WHITE)
        for dx, dy in [(-24, -10), (22, -16)]:
            ell(cv, land[0] + dx, land[1] + dy, 6, 6, WHITE)
    else:  # C: mug dominant centre-bottom, owl peeking from behind-left
        ell(cv, 560, 950, 320, 32, (120, 74, 44), alpha=0.35)
        hand = draw_owl(cv, 268, 388, 0.94, lid=0.62)
        draw_mug(cv, 588, 618, 530, heart_tilt=-14, heart_flip=1)
        spout = draw_pitcher(cv, 556, 420, 1.05)
        for i in range(3):
            ell(cv, 488 + i * 4, 438 + i * 21, 23, 15, OWL_DARK, outline=INK, ow=5)
        stream = bez(spout, (spout[0] + 68, spout[1] + 34), (604, 500), (586, 562))
        line(cv, stream, 12, WHITE)
        ell(cv, 586, 568, 21, 11, WHITE)
        for dx, dy in [(-28, -8), (26, -14), (4, -28)]:
            ell(cv, 586 + dx, 562 + dy, 6, 6, WHITE)
    return cv


def downsample(cv):
    """Box-downsample SSx to 1024x1024 RGB bytes."""
    out = bytearray(1024 * 1024 * 3)
    px = cv.px
    for y in range(1024):
        for x in range(1024):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += px[i]
                    g += px[i + 1]
                    b += px[i + 2]
            n = SS * SS
            o = (y * 1024 + x) * 3
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main(argv):
    out = argv[1] if len(argv) > 1 else "/output/entry.png"
    variant = (argv[2] if len(argv) > 2 else "D").upper()
    if variant not in ("A", "B", "C", "D", "E"):
        variant = "D"
    size = write_png(out, downsample(render(variant)))
    print(f"wrote {out} variant={variant} bytes={size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
