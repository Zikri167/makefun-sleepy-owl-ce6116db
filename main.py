#!/usr/bin/env python3
"""Sleepy owl barista latte-art illustration.

Pure Python 3 standard library, deterministic, offline.
Renders a 1024x1024 PNG. Default: variant A to /output/entry.png.
Optional local use:  python3 main.py [A|B|C|D] [output-path]
"""
import math
import os
import struct
import sys
import zlib

SS = 2                      # supersampling factor for clean edges
W = H = 1024
SW, SH = W * SS, H * SS

# palette
INK = (74, 44, 28)
BROWN = (150, 94, 56)
BROWN_D = (116, 68, 40)
BROWN_L = (186, 130, 84)
CREAM = (255, 243, 214)
BELLY = (252, 231, 196)
TEAL = (66, 150, 144)
TEAL_D = (42, 110, 108)
TEAL_L = (128, 196, 186)
COFFEE = (96, 56, 32)
COFFEE_L = (128, 80, 46)
FOAM = (255, 250, 236)
ORANGE = (240, 140, 52)
PINK = (246, 172, 150)
METAL = (196, 206, 214)
METAL_D = (140, 154, 166)
WOOD = (198, 140, 90)
WOOD_D = (164, 108, 64)
WHITE = (255, 255, 255)
BLACK = (46, 30, 22)


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)
        self._cache = {}

    def _bytes(self, color):
        b = self._cache.get(color)
        if b is None:
            b = bytes(color)
            self._cache[color] = b
        return b

    def span(self, y, x0, x1, color):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        start = (y * SW + x0) * 3
        self.px[start:start + (x1 - x0 + 1) * 3] = self._bytes(color) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self.span(y, int(x0 * SS), int(x1 * SS), color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for y in range(y0, y1 + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(y, int(cx - dx), int(cx + dx), color)

    def ellipse_o(self, cx, cy, rx, ry, color, ow=6, oc=INK):
        self.ellipse(cx, cy, rx + ow, ry + ow, oc)
        self.ellipse(cx, cy, rx, ry, color)

    def polygon(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    nodes.append(x1 + (yc - yy1) / (yy2 - yy1) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]), color)

    def thick_line(self, pts, width, color, taper=False):
        r0 = width / 2.0
        total = 0.0
        segs = []
        for i in range(len(pts) - 1):
            d = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            segs.append(d)
            total += d
        done = 0.0
        for i, d in enumerate(segs):
            steps = max(1, int(d / max(2.0, r0 * 0.7)))
            for k in range(steps + 1):
                t = k / steps
                x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t
                y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t
                frac = (done + d * t) / total if total else 0
                r = r0 * (1 - 0.55 * frac) if taper else r0
                self.ellipse(x, y, max(1.2, r), max(1.2, r), color)
            done += d

    def polygon_o(self, pts, color, ow=6, oc=INK):
        self.polygon(pts, color)
        self.thick_line(list(pts) + [pts[0]], ow * 2, oc)
        # refill slightly shrunk is skipped: outline sits centred on edge

    def downsample(self):
        out = bytearray(W * H * 3)
        src = self.px
        stride = SW * 3
        for y in range(H):
            r0 = (2 * y) * stride
            r1 = r0 + stride
            base = y * W * 3
            for x in range(W):
                i = x * 6
                o = base + x * 3
                out[o] = (src[r0 + i] + src[r0 + i + 3] + src[r1 + i] + src[r1 + i + 3]) >> 2
                out[o + 1] = (src[r0 + i + 1] + src[r0 + i + 4] + src[r1 + i + 1] + src[r1 + i + 4]) >> 2
                out[o + 2] = (src[r0 + i + 2] + src[r0 + i + 5] + src[r1 + i + 2] + src[r1 + i + 5]) >> 2
        return out


def bez(p0, p1, p2, p3, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def arc_pts(cx, cy, rx, ry, a0, a1, n=28):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
             cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def lerp(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


# ---------------------------------------------------------------- scene parts

def background(cv):
    top, bot = (253, 233, 199), (249, 203, 156)
    for y in range(SH):
        cv.span(y, 0, SW - 1, lerp(top, bot, y / SH))
    # arched morning window, upper centre-right
    wx0, wx1, wy0, wy1 = 452, 884, 64, 452
    arch = arc_pts((wx0 + wx1) / 2, wy0 + 150, (wx1 - wx0) / 2, 150, math.pi, 2 * math.pi)
    frame = [(wx0, wy1)] + arch + [(wx1, wy1)]
    cv.polygon_o(frame, (255, 241, 196), ow=9, oc=TEAL_D)
    # sun + hills inside
    cv.ellipse_o(742, 212, 62, 62, (255, 196, 84), ow=5, oc=(226, 146, 52))
    cv.polygon([(wx0 + 14, wy1 - 8), (wx0 + 14, 372), (560, 322), (668, 386),
                (wx1 - 14, 340), (wx1 - 14, wy1 - 8)], (168, 196, 150))
    cv.thick_line(frame + [frame[0]], 15, TEAL_D)
    cv.thick_line([((wx0 + wx1) / 2, wy0 + 6), ((wx0 + wx1) / 2, wy1)], 10, TEAL_D)
    cv.thick_line([(wx0 + 6, 300), (wx1 - 6, 300)], 10, TEAL_D)
    # sill
    cv.rect(wx0 - 18, wy1, wx1 + 18, wy1 + 22, WOOD_D)
    cv.rect(wx0 - 18, wy1, wx1 + 18, wy1 + 7, WOOD)
    # tiny plant on the table, far left (clear of the pitcher)
    cv.polygon_o([(58, 812), (66, 764), (112, 764), (120, 812)], (206, 110, 74), ow=4)
    for dx, dy in [(-18, -38), (0, -56), (20, -36)]:
        cv.ellipse_o(89 + dx, 764 + dy, 15, 25, (96, 160, 104), ow=3, oc=(64, 118, 76))
    # wall dots / light specks
    for x, y, r in [(120, 150, 9), (210, 96, 6), (352, 170, 7), (940, 130, 8), (90, 320, 6)]:
        cv.ellipse(x, y, r, r, (255, 248, 224))
    # table
    cv.polygon([(0, 806), (1024, 772), (1024, 1024), (0, 1024)], WOOD)
    cv.thick_line([(0, 806), (1024, 772)], 9, INK)
    for i, yy in enumerate([872, 938]):
        cv.thick_line([(0, yy + 14), (1024, yy - 20)], 5, WOOD_D)
    cv.rect(0, 986, 1024, 1024, WOOD_D)


def crooked_heart(cx, cy, w, h, bend=1.0, tilt=0.05):
    """Lopsided foam heart that still shouts 'heart' at a glance.

    The trick is the negative space: the top notch is a deep, sharp V cut
    well down between the lobes, so dark coffee shows through the wedge and
    splits the silhouette in two. The left lobe is fat and swollen high;
    the right lobe is a small deflated bump drooping far lower. From there
    the body narrows steadily and the bottom point kicks sideways, well
    off-centre from the notch -- that offset is the crooked joke. A slight
    overall tilt lifts the fat lobe and drops the sad one even further.
    """
    tip_x = 0.18 + 0.06 * bend
    notch = (0.06, -0.11)
    segs = [
        # out of the deep notch, steeply up and over the swollen left lobe
        (notch, (-0.06, -0.48), (-0.40, -0.58), (-0.51, -0.28)),
        # down the bulging left flank, starting to taper
        ((-0.51, -0.28), (-0.55, -0.02), (-0.45, 0.17), (-0.26, 0.31)),
        # narrowing sweep into the sideways-bent point
        ((-0.26, 0.31), (-0.08, 0.45), (tip_x - 0.12, 0.50), (tip_x, 0.60)),
        # back up the right side, sagging inward, much narrower
        ((tip_x, 0.60), (tip_x + 0.13, 0.42), (0.39, 0.24), (0.37, 0.01)),
        # the small right lobe: a low, droopy bump, nowhere near the left
        ((0.37, 0.01), (0.36, -0.15), (0.33, -0.27), (0.25, -0.27)),
        # plunge back down into the notch, closing the sharp V
        ((0.25, -0.27), (0.15, -0.26), (0.08, -0.20), notch),
    ]
    pts = []
    for p0, p1, p2, p3 in segs:
        for x, y in bez(p0, p1, p2, p3, n=20):
            px, py = x * w, y * h
            rx = px * math.cos(tilt) - py * math.sin(tilt)
            ry = px * math.sin(tilt) + py * math.cos(tilt)
            pts.append((cx + rx, cy + ry))
    return pts


def mug(cv, cx, rim_y, s, bend, drip=1.0):
    rx, ry = 218 * s, 98 * s
    body_h = 252 * s
    # saucer
    cv.ellipse_o(cx, rim_y + body_h + 26 * s, 252 * s, 40 * s, CREAM, ow=6)
    cv.ellipse(cx, rim_y + body_h + 22 * s, 196 * s, 28 * s, (238, 214, 176))
    # handle, kept high so its hole stays on the wall colour
    cv.ellipse_o(cx + rx + 30 * s, rim_y + 108 * s, 62 * s, 78 * s, TEAL, ow=6)
    cv.ellipse(cx + rx + 36 * s, rim_y + 108 * s, 35 * s, 50 * s, (249, 214, 170))
    # body: tapered, rounded bottom
    left = bez((cx - rx, rim_y), (cx - rx + 4 * s, rim_y + 150 * s),
               (cx - rx + 26 * s, rim_y + body_h - 40 * s), (cx - 150 * s, rim_y + body_h))
    bottom = bez((cx - 150 * s, rim_y + body_h), (cx - 60 * s, rim_y + body_h + 22 * s),
                 (cx + 60 * s, rim_y + body_h + 22 * s), (cx + 150 * s, rim_y + body_h))
    right = bez((cx + 150 * s, rim_y + body_h), (cx + rx - 26 * s, rim_y + body_h - 40 * s),
                (cx + rx - 4 * s, rim_y + 150 * s), (cx + rx, rim_y))
    body = left + bottom + right
    cv.polygon_o(body, TEAL, ow=7)
    # shading + highlight stripes
    cv.polygon([(cx - rx + 26 * s, rim_y + 60 * s), (cx - rx + 74 * s, rim_y + 60 * s),
                (cx - 128 * s, rim_y + body_h - 26 * s), (cx - 162 * s, rim_y + body_h - 26 * s)], TEAL_D)
    cv.polygon([(cx + 52 * s, rim_y + 78 * s), (cx + 82 * s, rim_y + 78 * s),
                (cx + 72 * s, rim_y + body_h - 44 * s), (cx + 46 * s, rim_y + body_h - 44 * s)], TEAL_L)
    # little painted dot row on mug
    for i in range(5):
        cv.ellipse(cx - 96 * s + i * 48 * s, rim_y + 208 * s, 10 * s, 10 * s, CREAM)
    # rim + coffee
    cv.ellipse_o(cx, rim_y, rx, ry, CREAM, ow=7)
    cv.ellipse(cx, rim_y, rx - 24 * s, ry - 20 * s, COFFEE)
    cv.ellipse(cx - 96 * s, rim_y - 34 * s, 76 * s, 28 * s, COFFEE_L)
    # the crooked heart, the gag. Shifted a touch right so the milk stream
    # lands on the fat left lobe and leaves the deep notch (with dark coffee
    # showing through it) completely uncovered. Most of the foam sits inside
    # the coffee ellipse; only the swollen lobe pokes above the rim and the
    # bent tip escapes over the front edge.
    heart = crooked_heart(cx + 4 * s, rim_y - 10 * s, 320 * s, 192 * s, bend=bend)
    cv.polygon(heart, FOAM)
    # thin warm-tan edge so the foam silhouette stays crisp even where it
    # crosses the pale rim -- shading, not a dark outline
    cv.thick_line(heart + [heart[0]], 10 * s, (214, 172, 124))
    cv.polygon(heart, FOAM)
    # inner echo of the same crooked outline, like the ring a real pour
    # leaves in the foam; it repeats the notch/lobes/tip cue inside
    echo = crooked_heart(cx + 4 * s, rim_y - 2 * s, 262 * s, 154 * s, bend=bend)
    cv.thick_line(echo + [echo[0]], 5 * s, (240, 220, 184))
    # splash dots
    for dx, dy, r in [(-172, -34, 9), (164, 30, 8), (142, -56, 6), (-150, 48, 6)]:
        cv.ellipse(cx + dx * s, rim_y + dy * s, r * s, r * s, FOAM)
    # foam drip escaping over the front rim, one connected blob
    dx = cx + 126 * s
    top_y = rim_y + ry - 18 * s
    drip_pts = [(dx - 26 * s, top_y), (dx + 26 * s, top_y),
                (dx + 17 * s, top_y + 52 * s * drip), (dx + 13 * s, top_y + 84 * s * drip),
                (dx - 13 * s, top_y + 84 * s * drip), (dx - 17 * s, top_y + 50 * s * drip)]
    cv.polygon(drip_pts, FOAM)
    cv.thick_line(drip_pts + [drip_pts[0]], 5 * s, (226, 194, 150))
    cv.polygon(drip_pts, FOAM)
    cv.ellipse(dx, top_y + 6 * s, 30 * s * drip, 18 * s, FOAM)
    cv.ellipse(dx, top_y + 86 * s * drip, 14 * s, 16 * s, FOAM)
    return (cx - 6 * s, rim_y)


def owl(cv, cx, cy, s, lid=0.75, expr=1.0, wing_to=None):
    # ear tufts, short and feathery (not cat ears)
    for sgn in (-1, 1):
        cv.polygon_o([(cx + sgn * 74 * s, cy - 132 * s), (cx + sgn * 132 * s, cy - 196 * s),
                      (cx + sgn * 124 * s, cy - 100 * s)], BROWN_D, ow=5)
        cv.polygon([(cx + sgn * 96 * s, cy - 128 * s), (cx + sgn * 140 * s, cy - 168 * s),
                    (cx + sgn * 126 * s, cy - 108 * s)], BROWN)
    # ruffled feather spikes along the top of the head only
    for i in range(11):
        a = math.pi * (1.14 + 0.72 * i / 10)
        bx, by = cx + 146 * s * math.cos(a), cy - 6 * s + 168 * s * math.sin(a)
        ln = (24 if i % 2 else 14) * s
        tip = (bx + ln * math.cos(a), by + ln * math.sin(a))
        side = a + math.pi / 2
        p1 = (bx + 13 * s * math.cos(side), by + 13 * s * math.sin(side))
        p2 = (bx - 13 * s * math.cos(side), by - 13 * s * math.sin(side))
        cv.polygon([p1, tip, p2], BROWN_D if i % 2 else BROWN)
    # body
    cv.ellipse_o(cx, cy, 150 * s, 176 * s, BROWN, ow=7)
    # cheek ruffles
    for sgn in (-1, 1):
        for j in range(3):
            bx, by = cx + sgn * 140 * s, cy - 40 * s + j * 44 * s
            cv.polygon([(bx, by - 16 * s), (bx + sgn * 34 * s, by + 8 * s), (bx, by + 26 * s)], BROWN_L)
    # belly
    cv.ellipse(cx, cy + 76 * s, 98 * s, 104 * s, BELLY)
    # far wing (left, resting)
    wing = bez((cx - 128 * s, cy - 30 * s), (cx - 196 * s, cy + 40 * s),
               (cx - 176 * s, cy + 140 * s), (cx - 104 * s, cy + 150 * s)) + \
           bez((cx - 104 * s, cy + 150 * s), (cx - 128 * s, cy + 70 * s),
               (cx - 116 * s, cy + 10 * s), (cx - 128 * s, cy - 30 * s))
    cv.polygon_o(wing, BROWN_D, ow=6)
    for j in range(3):
        cv.thick_line(bez((cx - 150 * s, cy + 30 * s + j * 36 * s),
                          (cx - 128 * s, cy + 52 * s + j * 36 * s),
                          (cx - 116 * s, cy + 66 * s + j * 36 * s),
                          (cx - 112 * s, cy + 92 * s + j * 36 * s)), 6 * s, BROWN)
    # reaching wing toward the pitcher, drawn before the apron so its
    # shoulder tucks behind the body and only the tapered arm emerges
    if wing_to:
        tx, ty = wing_to
        sx0, sy0 = cx + 92 * s, cy + 78 * s
        arm = bez((sx0, sy0), ((sx0 + tx) / 2 + 38 * s, (sy0 + ty) / 2 + 30 * s),
                  (tx - 20 * s, ty + 40 * s), (tx, ty))
        cv.thick_line(arm, 66 * s, INK, taper=True)
        cv.thick_line(arm, 54 * s, BROWN_D, taper=True)
        cv.thick_line(bez((sx0 + 10 * s, sy0 - 8 * s),
                          ((sx0 + tx) / 2 + 42 * s, (sy0 + ty) / 2 + 16 * s),
                          (tx - 18 * s, ty + 26 * s), (tx - 4 * s, ty - 2 * s)),
                      7 * s, BROWN)
        cv.ellipse_o(tx, ty, 21 * s, 17 * s, BROWN_D, ow=4)
    # apron: narrow bib flaring to a skirt, neck strap, waist tie
    apron = [(cx - 62 * s, cy + 2 * s), (cx + 62 * s, cy + 2 * s),
             (cx + 80 * s, cy + 84 * s), (cx + 104 * s, cy + 148 * s),
             (cx + 82 * s, cy + 176 * s), (cx - 82 * s, cy + 176 * s),
             (cx - 104 * s, cy + 148 * s), (cx - 80 * s, cy + 84 * s)]
    cv.polygon_o(apron, TEAL, ow=6)
    strap = bez((cx - 54 * s, cy + 6 * s), (cx - 44 * s, cy - 58 * s),
                (cx + 44 * s, cy - 58 * s), (cx + 54 * s, cy + 6 * s))
    cv.thick_line(strap, 19 * s, INK)
    cv.thick_line(strap, 11 * s, TEAL_D)
    cv.thick_line([(cx - 80 * s, cy + 84 * s), (cx + 80 * s, cy + 84 * s)], 13 * s, TEAL_D)
    cv.ellipse_o(cx - 88 * s, cy + 84 * s, 17 * s, 12 * s, TEAL_D, ow=3)
    # pocket + spoon
    cv.thick_line([(cx + 18 * s, cy + 96 * s), (cx + 44 * s, cy + 52 * s)], 9 * s, METAL_D)
    cv.ellipse_o(cx + 50 * s, cy + 44 * s, 13 * s, 18 * s, METAL, ow=3, oc=METAL_D)
    cv.polygon_o([(cx - 6 * s, cy + 96 * s), (cx + 66 * s, cy + 96 * s),
                  (cx + 60 * s, cy + 152 * s), (cx + 2 * s, cy + 152 * s)], TEAL_D, ow=5)
    # stray feather stuck on apron
    feather = bez((cx - 58 * s, cy + 128 * s), (cx - 30 * s, cy + 96 * s),
                  (cx - 6 * s, cy + 104 * s), (cx - 14 * s, cy + 140 * s)) + \
              bez((cx - 14 * s, cy + 140 * s), (cx - 36 * s, cy + 146 * s),
                  (cx - 52 * s, cy + 142 * s), (cx - 58 * s, cy + 128 * s))
    cv.polygon_o(feather, CREAM, ow=3, oc=BROWN_D)
    cv.thick_line([(cx - 54 * s, cy + 132 * s), (cx - 16 * s, cy + 112 * s)], 4 * s, BROWN_L)
    # facial discs
    cv.ellipse(cx - 58 * s, cy - 76 * s, 64 * s, 60 * s, BELLY)
    cv.ellipse(cx + 58 * s, cy - 76 * s, 64 * s, 60 * s, BELLY)
    # blush
    cv.ellipse(cx - 104 * s, cy - 34 * s, 24 * s * expr, 14 * s, PINK)
    cv.ellipse(cx + 104 * s, cy - 34 * s, 24 * s * expr, 14 * s, PINK)
    # sleepy left eye, half-shut rather than closed: the heavy lid sags
    # about three quarters of the way down at its lowest point, but the
    # eyeball is rolled low, so a crescent of white and the bottom of the
    # pupil still peek out sleepily underneath it
    ex, ey, erx, ery = cx - 58 * s, cy - 80 * s, 35 * s, 38 * s
    cv.ellipse_o(ex, ey, erx, ery, WHITE, ow=4)
    cv.ellipse(ex + 10 * s, ey + 19 * s, 17 * s, 19 * s, (92, 52, 30))
    cv.ellipse(ex + 11 * s, ey + 20 * s, 10 * s, 12 * s, BLACK)
    chord_y = ey - ery + 2 * ery * lid * 0.82
    lid_pts = []
    for i in range(21):
        a = math.pi + math.pi * i / 20          # top arc, left to right
        lid_pts.append((ex + erx * math.cos(a), ey + ery * math.sin(a)))
    sag = [(ex + erx - 2 * erx * i / 20,
            chord_y + 8 * s * math.sin(math.pi * i / 20)) for i in range(21)]
    cv.polygon(lid_pts + sag, (198, 140, 92))
    cv.thick_line(list(reversed(sag)), 8 * s, INK)
    # a drowsy glint low in the visible crescent, below the lid line
    cv.ellipse(ex + 5 * s, ey + 27 * s, 4.5 * s, 4.5 * s, WHITE)
    for k in (-0.55, 0.0, 0.55):                # drowsy lashes
        lx = ex + k * erx
        ly = chord_y + 8 * s * math.sin(math.pi * (0.5 - k / 2))
        cv.thick_line([(lx, ly), (lx + k * 10 * s, ly + 14 * s)], 6 * s, INK)
    # wide earnest right eye, staring at the heart
    ex2, ey2 = cx + 58 * s, cy - 80 * s
    cv.ellipse_o(ex2, ey2, 37 * s, 41 * s, WHITE, ow=4)
    cv.ellipse(ex2 + 12 * s, ey2 + 10 * s, 19 * s, 22 * s, (92, 52, 30))
    cv.ellipse(ex2 + 14 * s, ey2 + 12 * s, 11 * s, 13 * s, BLACK)
    cv.ellipse(ex2 + 8 * s, ey2 + 2 * s, 6 * s, 6 * s, WHITE)
    cv.ellipse(ex2 + 20 * s, ey2 + 20 * s, 3.5 * s, 3.5 * s, WHITE)
    # brows: one droopy, one raised earnest
    cv.thick_line(bez((cx - 96 * s, cy - 128 * s), (cx - 66 * s, cy - 116 * s),
                      (cx - 36 * s, cy - 118 * s), (cx - 22 * s, cy - 130 * s)), 9 * s, BROWN_D)
    cv.thick_line(bez((cx + 24 * s, cy - 140 * s), (cx + 56 * s, cy - 152 * s),
                      (cx + 88 * s, cy - 146 * s), (cx + 98 * s, cy - 132 * s)), 9 * s, BROWN_D)
    # beak, tiny and earnest
    cv.polygon_o([(cx - 17 * s, cy - 44 * s), (cx + 17 * s, cy - 44 * s),
                  (cx, cy - 16 * s)], ORANGE, ow=4)
    # feet on the table
    for sgn in (-1, 1):
        fx = cx + sgn * 56 * s
        cv.ellipse_o(fx, cy + 182 * s, 34 * s, 15 * s, ORANGE, ow=4)
        for t in (-16, 0, 16):
            cv.thick_line([(fx + t * s, cy + 172 * s), (fx + t * s, cy + 192 * s)], 5 * s, INK)
    # (reaching wing is drawn earlier, before the apron)


def pitcher_and_milk(cv, px, py, s, target):
    # milk stream first: a clear falling arc from spout down to the heart
    spout = (px + 76 * s, py + 2 * s)
    stream = bez(spout, (spout[0] + 58 * s, spout[1] + 26 * s),
                 (target[0] + 6 * s, target[1] - 110 * s), target, n=36)
    cv.thick_line(stream, 23 * s, (222, 206, 180), taper=True)
    cv.thick_line(stream, 16 * s, WHITE, taper=True)
    cv.ellipse(target[0], target[1] + 4 * s, 17 * s, 10 * s, WHITE)
    for dx, dy, r in [(44, 58, 6), (66, 104, 5)]:
        cv.ellipse(spout[0] + dx * s, spout[1] + dy * s, r * s, r * 1.6 * s, WHITE)
    # handle
    cv.thick_line(bez((px - 52 * s, py - 26 * s), (px - 104 * s, py - 6 * s),
                      (px - 100 * s, py + 58 * s), (px - 46 * s, py + 66 * s)), 15 * s, INK)
    cv.thick_line(bez((px - 52 * s, py - 26 * s), (px - 104 * s, py - 6 * s),
                      (px - 100 * s, py + 58 * s), (px - 46 * s, py + 66 * s)), 8 * s, METAL_D)
    # tilted jug body
    jug = [(px - 58 * s, py - 44 * s), (px + 30 * s, py - 58 * s),
           (px + 84 * s, py - 16 * s), (px + 66 * s, py + 4 * s),
           (px + 44 * s, py + 82 * s), (px - 34 * s, py + 96 * s),
           (px - 62 * s, py + 30 * s)]
    cv.polygon_o(jug, METAL, ow=6)
    cv.polygon([(px - 40 * s, py - 30 * s), (px - 8 * s, py - 38 * s),
                (px - 2 * s, py + 84 * s), (px - 26 * s, py + 88 * s)], (228, 236, 242))
    cv.ellipse_o(px - 8 * s, py - 50 * s, 52 * s, 15 * s, WHITE, ow=4, oc=METAL_D)


def steam(cv, cx, rim_y, s):
    # both curls on the right, clear of pitcher and milk stream
    for dx, ph in [(128, 0.0), (196, 1.4)]:
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((cx + dx * s + 22 * s * math.sin(ph + t * 5.2),
                        rim_y - 40 * s - t * 122 * s))
        cv.thick_line(pts, 15 * s, (242, 224, 198))
        cv.thick_line(pts, 9 * s, (255, 248, 230))


VARIANTS = {
    # owl(cx,cy,s)  mug(cx,rim_y,s)  bend drip lid expr owl_first
    "A": dict(owl=(312, 612, 1.00), mug=(692, 624, 1.00), bend=1.0, drip=1.0, lid=0.75, expr=1.0, owl_first=False, pdx=-150),
    "B": dict(owl=(288, 602, 1.00), mug=(596, 656, 1.12), bend=1.0, drip=1.0, lid=0.75, expr=1.0, owl_first=True, pdx=-110),
    "C": dict(owl=(326, 584, 1.24), mug=(736, 688, 0.82), bend=1.0, drip=1.0, lid=0.78, expr=1.35, owl_first=False, pdx=-150),
    "D": dict(owl=(312, 612, 1.00), mug=(692, 624, 1.00), bend=1.7, drip=1.25, lid=0.90, expr=1.1, owl_first=False, pdx=-150),
}
DEFAULT_VARIANT = "A"


def render(variant):
    cfg = VARIANTS[variant]
    cv = Canvas()
    background(cv)
    ocx, ocy, os_ = cfg["owl"]
    mcx, mrim, ms = cfg["mug"]
    px, py = mcx + cfg["pdx"] * ms, mrim - 168 * ms
    if cfg["owl_first"]:
        owl(cv, ocx, ocy, os_, lid=cfg["lid"], expr=cfg["expr"], wing_to=(px - 66, py + 30))
        heart_c = mug(cv, mcx, mrim, ms, cfg["bend"], cfg["drip"])
    else:
        heart_c = mug(cv, mcx, mrim, ms, cfg["bend"], cfg["drip"])
        owl(cv, ocx, ocy, os_, lid=cfg["lid"], expr=cfg["expr"], wing_to=(px - 66, py + 30))
    steam(cv, mcx, mrim, ms)
    pitcher_and_milk(cv, px, py, 0.92, (heart_c[0] - 18 * ms, heart_c[1] - 52 * ms))
    return cv.downsample()


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main(argv):
    variant = argv[1].upper() if len(argv) > 1 else DEFAULT_VARIANT
    if variant not in VARIANTS:
        variant = DEFAULT_VARIANT
    out = argv[2] if len(argv) > 2 else "/output/entry.png"
    size = write_png(out, render(variant))
    print(f"variant {variant} -> {out} ({size} bytes)")


if __name__ == "__main__":
    main(sys.argv)
