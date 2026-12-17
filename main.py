#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat -- one caption-free funny image.

Candidates drafted in-session (win method: submit only the sharpest):
  1. CHOSEN -- The giant orange cat has climbed on top of the frantic alarm
     clock and is using its violently ringing bells as a vibrating massage
     bed: belly up, head pillowed on one bell, one paw pinning the other
     bell silent, tail curled round the hammer, sleep bubbles rising. The
     clock below is buckling at the knees, sweating, screaming up at the
     cat, one arm shoving at the cat's belly. Fallen megaphone, tipped
     coffee and a snapped drumstick on the floor say it already tried
     everything. Twist: the alarm is not failing to reach the cat -- the
     cat is enjoying it.
  2. REJECTED -- Clock operating a tiny crane that lowers an anvil, a bucket
     of water and a brass band toward the cat's bed. Funny escalation, but
     three mechanisms plus a bed clutter the frame and the joke needs a
     second look to parse; weaker silhouette than one huge cat on one clock.
  3. REJECTED -- Clock dangling a fish and a catnip mouse over the cat,
     which sleep-eats both without opening its eyes. Cute, but bribery is
     a familiar gag and the clock reads as a fisherman, not an alarm clock
     straining at full volume; the frantic-vs-blissful contrast is softer.

No text, letters or numbers anywhere in the picture (tick marks only).
Pure standard library: a small supersampled rasteriser writes a 1024x1024
PNG to $OUTPUT_DIR/entry.png (default /output/entry.png).
"""

import math
import os
import struct
import zlib

SS = 2            # supersampling factor, downsampled at the end
W = H = 1024      # final image size
INK = (64, 38, 34)


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)
        self.dy = 0.0   # vertical offset for a whole layer (the cat)

    def _set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def fill(self, c):
        self.px[:] = bytes(c) * (self.w * self.h)

    def rect(self, x0, y0, x1, y1, c):
        y0, y1 = y0 + self.dy, y1 + self.dy
        x0, y0 = max(0, int(x0 * SS)), max(0, int(y0 * SS))
        x1, y1 = min(self.w, int(x1 * SS)), min(self.h, int(y1 * SS))
        row = bytes(c) * max(0, x1 - x0)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def poly(self, pts, c):
        pts = [(x * SS, (y + self.dy) * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
            nodes = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for a, b in zip(nodes[::2], nodes[1::2]):
                a, b = max(0, int(a)), min(self.w, int(b) + 1)
                if b > a:
                    i = (y * self.w + a) * 3
                    self.px[i:i + (b - a) * 3] = bytes(c) * (b - a)

    def ellipse(self, cx, cy, rx, ry, c, deg=0.0):
        if deg == 0.0:
            cy += self.dy
            # Analytic scanlines: one sqrt per row instead of testing
            # every polygon edge on every row.
            for yy in range(max(0, int((cy - ry) * SS)),
                            min(self.h, int((cy + ry) * SS) + 1)):
                t = (yy / SS - cy) / ry
                if abs(t) >= 1.0:
                    continue
                half = rx * math.sqrt(1.0 - t * t)
                a = max(0, int((cx - half) * SS))
                b = min(self.w, int((cx + half) * SS) + 1)
                if b > a:
                    i = (yy * self.w + a) * 3
                    self.px[i:i + (b - a) * 3] = bytes(c) * (b - a)
            return
        a = math.radians(deg)
        pts = []
        for i in range(72):
            t = 2 * math.pi * i / 72
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                        cy + ex * math.sin(a) + ey * math.cos(a)))
        self.poly(pts, c)

    def disc(self, cx, cy, r, c):
        self.ellipse(cx, cy, r, r, c)

    def capsule(self, x1, y1, x2, y2, width, c):
        # Thick segment as a rectangle plus round caps: scanline-fast,
        # unlike a per-pixel distance test, so the 60s sandbox budget
        # is never in danger even at 2x supersampling.
        r = width / 2.0
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * r, dx / length * r
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], c)
        self.disc(x1, y1, r, c)
        self.disc(x2, y2, r, c)

    def line(self, pts, width, c):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            self.capsule(x1, y1, x2, y2, width, c)

    def arc(self, cx, cy, r, a0, a1, width, c, ry=None):
        ry = r if ry is None else ry
        steps = max(8, int(abs(a1 - a0) * r / 6))
        pts = [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
                cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
               for i in range(steps + 1)]
        self.line(pts, width, c)

    def bezier(self, p0, p1, p2, p3, width, c):
        pts = []
        for i in range(41):
            t = i / 40.0
            u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                        3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] +
                        3 * u * t * t * p2[1] + t**3 * p3[1]))
        self.line(pts, width, c)

    def outlined_ellipse(self, cx, cy, rx, ry, c, deg=0.0, ow=7):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, deg)
        self.ellipse(cx, cy, rx, ry, c, deg)

    def downsample(self):
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * self.w + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += self.px[i]
                        g += self.px[i + 1]
                        b += self.px[i + 2]
                o = (y * W + x) * 3
                n = SS * SS
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


# Palette
WALL = (191, 227, 216)
WALL_D = (168, 212, 198)
FLOOR = (232, 176, 125)
FLOOR_D = (214, 154, 102)
RUG = (196, 74, 74)
RUG_D = (172, 58, 58)
RED = (226, 59, 59)
RED_D = (190, 40, 44)
CREAM = (255, 243, 214)
GOLD = (242, 177, 52)
GOLD_D = (214, 144, 30)
ORANGE = (242, 140, 40)
ORANGE_D = (214, 108, 24)
BELLY = (255, 226, 178)
PINK = (244, 143, 160)
TEAL = (43, 138, 148)
TEAL_D = (32, 112, 122)
WHITE = (255, 255, 255)
SWEAT = (110, 190, 235)
WOOD = (150, 98, 58)


def draw(cv):
    # ---- room: mint wall, wooden floor, round rug, morning window ----
    cv.fill(WALL)
    for i in range(6):
        cv.rect(0, i * 150, W, i * 150 + 5, WALL_D)
    cv.rect(0, 838, W, H, FLOOR)
    for x in range(-200, 1200, 170):
        cv.line([(x, 838), (x - 90, H)], 5, FLOOR_D)
    cv.rect(0, 830, W, 842, INK)
    cv.ellipse(512, 928, 430, 78, RUG_D)
    cv.ellipse(512, 922, 430, 78, RUG)
    cv.ellipse(512, 922, 340, 56, (206, 92, 86))

    # round window with the rising sun (it is morning, after all)
    cv.disc(128, 140, 92, INK)
    cv.disc(128, 140, 84, (255, 236, 170))
    cv.poly([(84, 172)] + [(128 + 44 * math.cos(math.radians(a)),
             172 + 44 * math.sin(math.radians(a))) for a in range(180, 361, 10)]
            + [(172, 172)], GOLD)
    cv.line([(128, 56), (128, 224)], 9, INK)
    cv.line([(44, 140), (212, 140)], 9, INK)
    for ang in (200, 235, 270, 305, 340):
        x1 = 128 + 58 * math.cos(math.radians(ang))
        y1 = 168 + 58 * math.sin(math.radians(ang))
        x2 = 128 + 76 * math.cos(math.radians(ang))
        y2 = 168 + 76 * math.sin(math.radians(ang))
        cv.capsule(x1, y1, x2, y2, 8, GOLD_D)

    # ---- clock legs buckling under the weight, shoes splayed ----
    cv.capsule(415, 790, 372, 872, 34, INK)
    cv.capsule(415, 790, 372, 872, 22, RED_D)
    cv.capsule(609, 790, 662, 868, 34, INK)
    cv.capsule(609, 790, 662, 868, 22, RED_D)
    for (x, flip) in ((372, -1), (662, 1)):   # little boots, toes splayed
        boot = [(x, 852), (x + 34 * flip, 852), (x + 40 * flip, 884),
                (x + 96 * flip, 890), (x + 98 * flip, 914), (x - 8 * flip, 914)]
        cv.poly(boot, INK)
        cv.poly([(bx + (4 if flip > 0 else -4), by - 5) for bx, by in boot], TEAL)
    # knee tremble marks
    for (x, y) in ((330, 828), (700, 824)):
        cv.arc(x, y, 26, -50, 50, 7, INK)
        cv.arc(x, y, 42, -45, 45, 7, INK)

    # ---- clock arms: left flailing, right shoving at the cat ----
    cv.bezier((292, 640), (196, 610), (150, 520), (168, 428), 40, INK)
    cv.bezier((292, 640), (196, 610), (150, 520), (168, 428), 26, RED_D)
    cv.disc(168, 420, 34, INK)
    cv.disc(168, 420, 27, CREAM)          # flailing hand
    for ang in (150, 185, 220, 255):
        x2 = 168 + 52 * math.cos(math.radians(ang))
        y2 = 420 + 52 * math.sin(math.radians(ang))
        cv.capsule(168, 420, x2, y2, 13, INK)
        cv.capsule(168, 420, x2, y2, 8, CREAM)
    cv.bezier((736, 628), (824, 566), (838, 470), (792, 398), 40, INK)
    cv.bezier((736, 628), (824, 566), (838, 470), (792, 398), 26, RED_D)
    cv.disc(788, 392, 32, INK)
    cv.disc(788, 392, 25, CREAM)          # hand flat against the cat

    # ---- bells and hammer (cat lies across them) ----
    cv.capsule(356, 452, 222, 408, 30, INK)
    cv.capsule(668, 452, 802, 408, 30, INK)
    cv.outlined_ellipse(196, 392, 104, 62, GOLD, deg=-42)
    cv.ellipse(172, 368, 58, 28, (250, 199, 92), deg=-42)
    cv.outlined_ellipse(828, 392, 104, 62, GOLD, deg=42)
    cv.ellipse(804, 368, 58, 28, (250, 199, 92), deg=42)
    cv.capsule(392, 300, 368, 196, 20, INK)   # hammer wagging over the cat
    cv.disc(364, 186, 29, INK)
    cv.disc(364, 186, 21, RED)
    for r in (52, 84):
        cv.arc(364, 186, r, 200, 320, 10, INK)
    # short ringing arcs flying off both bells
    for r in (122, 154):
        cv.arc(828, 392, r, -64, -6, 11, INK)
        cv.arc(196, 392, r, 186, 244, 11, INK)

    # ---- clock body and face ----
    cv.disc(512, 612, 258, INK)
    cv.disc(512, 612, 248, RED)
    cv.arc(512, 612, 232, 115, 205, 26, RED_D)
    cv.disc(512, 612, 204, INK)
    cv.disc(512, 612, 196, CREAM)
    for i in range(12):                    # tick marks, never numbers
        ang = math.radians(i * 30 - 90)
        big = i % 3 == 0
        r1 = 158 if big else 168
        cv.capsule(512 + r1 * math.cos(ang), 612 + r1 * math.sin(ang),
                   512 + 184 * math.cos(ang), 612 + 184 * math.sin(ang),
                   13 if big else 8, INK)
    # hands thrown up in horror, either side of the nose pin
    cv.capsule(512, 648, 428, 552, 20, INK)
    cv.capsule(512, 648, 612, 566, 15, INK)
    cv.disc(512, 648, 19, INK)
    cv.disc(512, 648, 11, GOLD)

    # panicked face: eyes rolled up at the cat, screaming mouth
    for cx in (442, 582):
        cv.outlined_ellipse(cx, 548, 44, 52, WHITE)
        cv.disc(cx, 522, 17, INK)          # pupils staring straight up
        cv.disc(cx + 6, 515, 6, WHITE)
    cv.arc(442, 492, 46, 195, 330, 12, INK)   # raised brows
    cv.arc(582, 492, 46, 210, 345, 12, INK)
    cv.outlined_ellipse(512, 724, 52, 62, (122, 32, 38))   # open scream
    cv.ellipse(512, 756, 34, 26, PINK)                     # tongue
    cv.ellipse(398, 668, 34, 20, (246, 168, 150))          # flushed cheeks
    cv.ellipse(626, 668, 34, 20, (246, 168, 150))
    # sweat flying off in every direction
    for (x, y, ang) in ((318, 520, 200), (706, 512, -20), (352, 700, 160),
                        (678, 706, 20)):
        dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        cv.poly([(x + 34 * dx, y + 34 * dy),
                 (x - 16 * dy, y + 16 * dx), (x + 16 * dy, y - 16 * dx)], INK)
        cv.poly([(x + 27 * dx, y + 27 * dy),
                 (x - 11 * dy, y + 11 * dx), (x + 11 * dy, y - 11 * dx)], SWEAT)
        cv.disc(x, y, 15, SWEAT)

    # ---- THE CAT: sprawled belly-up across the bells, fast asleep ----
    cv.dy = -44   # hoist the whole cat so both bells peek out beneath it
    # tail hanging down the left side, tip curled round the hammer side
    cv.bezier((196, 330), (108, 420), (104, 560), (176, 640), 62, INK)
    cv.bezier((196, 330), (108, 420), (104, 560), (176, 640), 46, ORANGE)
    for t in (0.25, 0.5, 0.75):
        x = 150 - 34 * math.sin(t * math.pi)
        y = 360 + 250 * t
        cv.capsule(x - 20, y, x + 20, y + 14, 13, ORANGE_D)
    cv.disc(182, 646, 30, ORANGE_D)

    # hind leg dangling over the left bell, paw pads to the viewer
    cv.bezier((300, 372), (238, 440), (228, 520), (262, 586), 84, INK)
    cv.bezier((300, 372), (238, 440), (228, 520), (262, 586), 68, ORANGE)
    cv.outlined_ellipse(268, 612, 46, 54, BELLY, deg=12)
    cv.ellipse(268, 630, 24, 18, PINK, deg=12)
    for (x, y) in ((238, 588), (266, 578), (294, 588)):
        cv.ellipse(x, y, 11, 14, PINK)

    # great round body across the top of the clock
    cv.outlined_ellipse(500, 300, 312, 130, ORANGE, deg=-4, ow=8)
    cv.ellipse(486, 336, 218, 78, BELLY, deg=-4)          # cream belly up
    for (x, y, a) in ((300, 222, -70), (420, 196, -84), (548, 192, -96),
                      (664, 210, -110)):
        cv.capsule(x, y, x + 34 * math.cos(math.radians(a + 90)),
                   y + 44, 17, ORANGE_D)                  # back stripes
    # teal blanket draped over the belly, curved top, scalloped hem
    blanket = ([(398 + 22 * i, 300 - 34 * math.sin(i * math.pi / 10))
                for i in range(11)] +
               [(618 - 22 * i, 404 + 13 * math.sin(i * 2.1)) for i in range(11)])
    cv.poly(blanket, TEAL)
    cv.line(blanket + [blanket[0]], 9, INK)
    for (x, y) in ((452, 330), (536, 312), (578, 366), (486, 380), (428, 372)):
        cv.disc(x, y, 14, (120, 205, 205))

    # bells redrawn flanking the cat so the alarm reads at a glance:
    # the cat is lying in the gap between them, deaf to both
    cv.outlined_ellipse(258, 446, 94, 57, GOLD, deg=-38)
    cv.ellipse(236, 424, 52, 26, (250, 199, 92), deg=-38)
    cv.outlined_ellipse(766, 446, 94, 57, GOLD, deg=38)
    cv.ellipse(744, 424, 52, 26, (250, 199, 92), deg=38)
    for r in (114, 144):
        cv.arc(766, 446, r, -62, -8, 11, INK)
        cv.arc(258, 446, r, 188, 242, 11, INK)

    # front paw pinning the right bell silent
    cv.bezier((700, 330), (756, 392), (770, 446), (752, 492), 76, INK)
    cv.bezier((700, 330), (756, 392), (770, 446), (752, 492), 60, ORANGE)
    cv.outlined_ellipse(748, 512, 50, 42, BELLY, deg=-14)
    for (x, y) in ((718, 522), (748, 532), (778, 520)):
        cv.ellipse(x, y, 10, 13, PINK)
    # other front paw curled blissfully in the air
    cv.bezier((640, 252), (612, 176), (556, 138), (500, 146), 70, INK)
    cv.bezier((640, 252), (612, 176), (556, 138), (500, 146), 54, ORANGE)
    cv.outlined_ellipse(488, 150, 44, 38, BELLY, deg=18)
    for (x, y) in ((462, 138), (490, 128), (516, 140)):
        cv.ellipse(x, y, 10, 13, PINK)

    # head pillowed on the right bell, utterly asleep
    cv.outlined_ellipse(818, 300, 88, 40, WHITE, deg=18)   # little pillow
    cv.poly([(742, 236), (716, 140), (806, 186)], INK)     # ears
    cv.poly([(748, 226), (732, 158), (794, 192)], ORANGE)
    cv.poly([(762, 214), (752, 176), (786, 196)], PINK)
    cv.poly([(884, 224), (936, 142), (952, 248)], INK)
    cv.poly([(886, 216), (928, 160), (940, 238)], ORANGE)
    cv.poly([(896, 210), (922, 178), (930, 228)], PINK)
    cv.outlined_ellipse(838, 292, 118, 104, ORANGE, deg=6, ow=8)
    cv.ellipse(838, 344, 66, 44, BELLY, deg=6)              # muzzle
    for (x, y) in ((792, 206), (838, 196), (884, 208)):    # forehead stripes
        cv.capsule(x, y, x, y + 34, 14, ORANGE_D)
    cv.arc(786, 292, 30, 15, 165, 11, INK)                  # closed eyes
    cv.arc(884, 292, 30, 15, 165, 11, INK)
    cv.poly([(820, 330), (856, 330), (838, 352)], INK)      # nose
    cv.poly([(826, 334), (850, 334), (838, 348)], PINK)
    cv.arc(820, 352, 20, 10, 160, 8, INK)                   # contented mouth
    cv.arc(856, 352, 20, 20, 170, 8, INK)
    cv.ellipse(838, 386, 16, 22, PINK)                      # tongue tip out
    for (x1, y1, x2, y2) in ((742, 330, 664, 312), (744, 352, 668, 356),
                             (932, 330, 1006, 310), (930, 352, 1004, 358)):
        cv.capsule(x1, y1, x2, y2, 6, INK)                  # whiskers
    # sleep bubbles drifting up from the nose (no letters, ever)
    for (x, y, r) in ((872, 300, 13), (902, 252, 19), (940, 192, 27)):
        cv.disc(x, y, r, INK)
        cv.disc(x, y, r - 5, (214, 240, 248))
        cv.disc(x - r // 3, y - r // 3, max(4, r // 4), WHITE)

    cv.dy = 0
    # clock's free arm waving a cymbal it has clearly been crashing
    cv.bezier((728, 676), (828, 668), (882, 612), (884, 540), 40, INK)
    cv.bezier((728, 676), (828, 668), (882, 612), (884, 540), 26, RED_D)
    cv.outlined_ellipse(884, 506, 62, 62, GOLD)
    cv.ellipse(884, 506, 40, 40, (250, 199, 92))
    cv.disc(884, 506, 17, INK)
    cv.disc(884, 506, 11, GOLD_D)
    for r in (84, 112):
        cv.arc(884, 506, r, -50, 50, 10, INK)

    # ---- floor props: it has already tried everything ----
    # fallen megaphone, left
    cv.poly([(96, 902), (238, 856), (252, 946), (110, 958)], INK)
    cv.poly([(106, 904), (232, 864), (244, 938), (116, 950)], TEAL)
    cv.ellipse(240, 901, 20, 46, INK, deg=8)
    cv.ellipse(240, 901, 13, 38, TEAL_D, deg=8)
    cv.capsule(150, 950, 138, 986, 16, INK)
    # tipped coffee mug and spill, right
    cv.ellipse(856, 952, 92, 20, (120, 72, 40))
    cv.outlined_ellipse(884, 918, 54, 40, WHITE, deg=-24)
    cv.ellipse(884, 918, 40, 28, (150, 98, 58), deg=-24)
    cv.arc(938, 902, 26, -70, 110, 11, INK)
    # snapped drumstick
    cv.capsule(596, 962, 700, 934, 15, INK)
    cv.capsule(596, 962, 700, 934, 9, WOOD)
    cv.disc(588, 964, 17, INK)
    cv.disc(588, 964, 12, WOOD)
    cv.capsule(742, 922, 812, 956, 15, INK)
    cv.capsule(742, 922, 812, 956, 9, WOOD)


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = Canvas(W * SS, H * SS)
    draw(cv)
    write_png(os.path.join(out_dir, "entry.png"), cv.downsample())


if __name__ == "__main__":
    main()
