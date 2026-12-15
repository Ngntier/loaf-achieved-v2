"""Loaf Achieved: a flour-dusted robot's first sourdough.

Pure-stdlib renderer: hand-rolled shapes on a 2x supersampled buffer,
box-downsampled to 1024x1024, written as PNG via zlib/struct.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
S = 2                      # supersample factor
RW, RH = W * S, H * S
buf = bytearray(RW * RH * 3)
rng = random.Random(20261215)


def _blend(i, c, a):
    if a >= 0.999:
        buf[i], buf[i + 1], buf[i + 2] = c
    elif a > 0.003:
        ia = 1.0 - a
        buf[i] = int(buf[i] * ia + c[0] * a)
        buf[i + 1] = int(buf[i + 1] * ia + c[1] * a)
        buf[i + 2] = int(buf[i + 2] * ia + c[2] * a)


def rect(x0, y0, x1, y1, c, a=1.0):
    x0, y0 = max(0, int(x0 * S)), max(0, int(y0 * S))
    x1, y1 = min(RW, int(x1 * S)), min(RH, int(y1 * S))
    if a >= 0.999:
        row = bytes(c) * (x1 - x0)
        for y in range(y0, y1):
            i = (y * RW + x0) * 3
            buf[i:i + len(row)] = row
    else:
        for y in range(y0, y1):
            i = (y * RW + x0) * 3
            for _ in range(x0, x1):
                _blend(i, c, a)
                i += 3


def ellipse(cx, cy, rx, ry, c, a=1.0, rot=0.0):
    r = max(rx, ry)
    x0, x1 = int((cx - r) * S), int((cx + r) * S) + 1
    y0, y1 = int((cy - r) * S), int((cy + r) * S) + 1
    cosr, sinr = math.cos(rot), math.sin(rot)
    for py in range(max(0, y0), min(RH, y1)):
        dy = (py + 0.5) / S - cy
        i = (py * RW + max(0, x0)) * 3
        for px in range(max(0, x0), min(RW, x1)):
            dx = (px + 0.5) / S - cx
            u = (dx * cosr + dy * sinr) / rx
            v = (-dx * sinr + dy * cosr) / ry
            d = u * u + v * v
            if d < 1.0:
                _blend(i, c, a)
            i += 3


def circle(cx, cy, r, c, a=1.0):
    ellipse(cx, cy, r, r, c, a)


def rrect(x0, y0, x1, y1, rad, c, a=1.0):
    rect(x0 + rad, y0, x1 - rad, y1, c, a)
    rect(x0, y0 + rad, x1, y1 - rad, c, a)
    for cx, cy in ((x0 + rad, y0 + rad), (x1 - rad, y0 + rad),
                   (x0 + rad, y1 - rad), (x1 - rad, y1 - rad)):
        circle(cx, cy, rad, c, a)


def poly(pts, c, a=1.0):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    y0, y1 = max(0, int(min(ys) * S)), min(RH, int(max(ys) * S) + 1)
    n = len(pts)
    for py in range(y0, y1):
        y = (py + 0.5) / S
        hits = []
        for k in range(n):
            xa, ya = pts[k]
            xb, yb = pts[(k + 1) % n]
            if (ya <= y < yb) or (yb <= y < ya):
                hits.append(xa + (y - ya) / (yb - ya) * (xb - xa))
        hits.sort()
        for k in range(0, len(hits) - 1, 2):
            xa = max(0, int(hits[k] * S))
            xb = min(RW, int(hits[k + 1] * S) + 1)
            i = (py * RW + xa) * 3
            if a >= 0.999 and xb > xa:
                row = bytes(c) * (xb - xa)
                buf[i:i + len(row)] = row
            else:
                for _ in range(xa, xb):
                    _blend(i, c, a)
                    i += 3


def line(x0, y0, x1, y1, w, c, a=1.0):
    """Thick round-capped segment."""
    hw = w / 2.0
    minx, maxx = min(x0, x1) - hw, max(x0, x1) + hw
    miny, maxy = min(y0, y1) - hw, max(y0, y1) + hw
    vx, vy = x1 - x0, y1 - y0
    ll = vx * vx + vy * vy or 1.0
    for py in range(max(0, int(miny * S)), min(RH, int(maxy * S) + 1)):
        y = (py + 0.5) / S
        i = (py * RW + max(0, int(minx * S))) * 3
        for px in range(max(0, int(minx * S)), min(RW, int(maxx * S) + 1)):
            x = (px + 0.5) / S
            t = max(0.0, min(1.0, ((x - x0) * vx + (y - y0) * vy) / ll))
            dx, dy = x - (x0 + t * vx), y - (y0 + t * vy)
            if dx * dx + dy * dy <= hw * hw:
                _blend(i, c, a)
            i += 3


def curve(pts, w, c, a=1.0):
    """Smooth stroke through points (Catmull-Rom sampled)."""
    ext = [pts[0]] + list(pts) + [pts[-1]]
    prev = None
    for k in range(len(ext) - 3):
        p0, p1, p2, p3 = ext[k:k + 4]
        for step in range(17):
            t = step / 16.0
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            if prev is not None:
                line(prev[0], prev[1], x, y, w, c, a)
            prev = (x, y)


def puff(cx, cy, r, c=(255, 252, 245), a=0.85):
    """Soft flour cloud: layered translucent blobs."""
    for scale, alpha in ((1.0, a * 0.35), (0.72, a * 0.55), (0.45, a * 0.8)):
        for dx, dy, rr in ((0, 0, 1.0), (-0.55, 0.18, 0.62), (0.55, 0.15, 0.66),
                           (-0.25, -0.35, 0.55), (0.3, -0.32, 0.58)):
            ellipse(cx + dx * r, cy + dy * r, rr * r * scale,
                    rr * r * 0.72 * scale, c, alpha)


def speckles(cx, cy, rx, ry, n, c=(255, 253, 248), rmax=5.0, amax=0.9):
    for _ in range(n):
        ang = rng.uniform(0, math.tau)
        rad = math.sqrt(rng.random())
        x, y = cx + math.cos(ang) * rad * rx, cy + math.sin(ang) * rad * ry
        circle(x, y, rng.uniform(1.2, rmax), c, rng.uniform(0.35, amax))


# ---------------------------------------------------------------- palette
CREAM = (255, 246, 230)
FLOUR = (255, 253, 248)
TEAL = (92, 168, 160)
TEAL_D = (52, 108, 106)
TEAL_L = (148, 208, 198)
RED = (214, 90, 76)
AMBER = (255, 176, 66)
BROWN = (92, 54, 34)
CRUST = (206, 132, 64)
CRUST_D = (160, 90, 40)
CRUST_L = (236, 176, 102)


def background():
    top, bot = (250, 231, 196), (242, 198, 146)
    for y in range(H):
        t = y / H
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        rect(0, y, W, y + 1, c)
    # arched morning window = warm halo behind the hero
    for grow, c in ((16, (198, 112, 72)), (0, (255, 242, 208))):
        rect(238 - grow, 300, 786 + grow, 824, c)
        circle(512, 300, 274 + grow, c)
    circle(648, 238, 74, (255, 214, 130), 0.75)          # low sun
    circle(648, 238, 52, (255, 226, 158), 0.9)
    rect(502, 300, 522, 824, (222, 158, 104), 0.55)      # mullions
    rect(246, 452, 778, 470, (222, 158, 104), 0.45)
    # shelf with jars, left
    rect(52, 268, 228, 284, (150, 94, 56))
    rect(52, 284, 228, 292, (124, 74, 42))
    for x, hgt, c in ((78, 74, (232, 170, 96)), (128, 96, (214, 90, 76)),
                      (180, 64, (148, 208, 198))):
        rrect(x - 20, 268 - hgt, x + 20, 268, 9, c)
        rect(x - 22, 268 - hgt - 12, x + 22, 268 - hgt, BROWN)
        ellipse(x - 7, 268 - hgt / 2, 6, hgt / 3, FLOUR, 0.35)
    # pendant lamp, right
    line(892, 0, 892, 118, 7, BROWN)
    poly([(838, 190), (946, 190), (916, 112), (868, 112)], RED)
    ellipse(892, 196, 58, 16, (255, 214, 130), 0.85)
    circle(892, 208, 17, (255, 236, 180))
    # countertop
    rect(0, 806, W, H, (166, 104, 62))
    rect(0, 806, W, 836, (196, 132, 80))
    rect(0, 836, W, 844, (140, 84, 48))
    for y in (896, 956):
        rect(0, y, W, y + 5, (146, 90, 52), 0.7)
    for x in (150, 430, 720, 940):
        rect(x, 844, x + 5, H, (146, 90, 52), 0.45)


def loaf_and_board():
    # wooden board, tilted down to the right: the loaf is escaping
    poly([(176, 322), (848, 392), (858, 436), (186, 366)], (150, 94, 56))
    poly([(176, 322), (848, 392), (852, 412), (180, 342)], (188, 128, 76))
    line(230, 338, 800, 402, 5, (150, 94, 56), 0.55)
    # the loaf: big lopsided dome leaning right, sagging over the edge
    ellipse(520, 262, 302, 140, CRUST_D, 1.0, 0.13)
    ellipse(512, 244, 296, 138, CRUST, 1.0, 0.13)
    ellipse(352, 212, 150, 104, CRUST, 1.0, -0.12)        # lopsided left peak
    ellipse(742, 322, 118, 96, CRUST, 1.0, 0.55)          # sagging bulge
    ellipse(768, 368, 62, 74, CRUST, 1.0, 0.35)           # droop over edge
    ellipse(786, 420, 24, 38, CRUST, 1.0, 0.2)            # drip, still attached
    ellipse(420, 190, 190, 66, CRUST_L, 0.75, 0.13)       # baked highlight
    ellipse(300, 232, 84, 58, CRUST_L, 0.55, 0.3)
    ellipse(520, 352, 270, 42, CRUST_D, 0.55, 0.13)       # underside shade
    # flour dusting on top: patchy, crust still shows through
    ellipse(408, 158, 128, 34, FLOUR, 0.5, 0.08)
    ellipse(580, 176, 96, 28, FLOUR, 0.42, 0.16)
    ellipse(292, 196, 62, 24, FLOUR, 0.5, 0.25)
    ellipse(478, 140, 70, 20, FLOUR, 0.45, 0.05)
    speckles(500, 200, 240, 55, 90, FLOUR, 4.5, 0.85)
    # proud score slashes, opening pale
    for cx, cy, ln in ((360, 232, 96), (512, 212, 112), (652, 238, 92)):
        curve([(cx - ln / 2, cy + 16), (cx - ln / 6, cy - 8),
               (cx + ln / 6, cy - 10), (cx + ln / 2, cy + 20)],
              21, (250, 226, 180))
        curve([(cx - ln / 2, cy + 24), (cx, cy + 2), (cx + ln / 2, cy + 28)],
              7, CRUST_D, 0.7)
    # steam curls
    for x, ph in ((372, 0), (540, 26), (690, 8)):
        curve([(x, 128), (x - 22, 92), (x + 20, 58), (x - 8, 24 + ph)],
              13, FLOUR, 0.55)


def robot():
    # arms first, hoisting: shoulder -> elbow -> hand under the board
    for sx, ex, ey, hx, hy in ((386, 252, 566, 292, 372),
                               (638, 778, 584, 742, 428)):
        line(sx, 706, ex, ey, 54, TEAL_D)
        line(sx, 706, ex, ey, 40, TEAL)
        line(ex, ey, hx, hy, 48, TEAL_D)
        line(ex, ey, hx, hy, 35, TEAL)
        circle(ex, ey, 31, TEAL_D)
        circle(ex, ey, 17, TEAL_L)
        circle(ex, ey, 7, BROWN)
    # stubby legs + red shoes on the counter
    for x in (452, 572):
        rrect(x - 27, 838, x + 27, 916, 20, TEAL_D)
        ellipse(x + (6 if x > 512 else -6), 924, 56, 26, RED)
        ellipse(x + (6 if x > 512 else -6), 912, 50, 18, (232, 116, 98))
    # body
    poly([(392, 676), (632, 676), (664, 862), (360, 862)], TEAL_D)
    poly([(404, 676), (620, 676), (648, 850), (376, 850)], TEAL)
    ellipse(512, 700, 112, 40, TEAL_L, 0.55)
    # flour-white apron
    poly([(438, 682), (586, 682), (620, 856), (404, 856)], (238, 228, 210))
    poly([(450, 690), (574, 690), (604, 846), (420, 846)], FLOUR)
    line(450, 692, 512, 640, 15, RED)                     # neck strap
    line(574, 692, 512, 640, 15, RED)
    rrect(462, 776, 562, 844, 14, (244, 236, 222))        # pocket
    rrect(462, 776, 562, 798, 10, (226, 214, 192))
    circle(512, 822, 14, RED)                             # stitched heart
    circle(500, 813, 10, RED)
    circle(524, 813, 10, RED)
    poly([(492, 817), (532, 817), (512, 842)], RED)
    speckles(512, 772, 86, 76, 110, (255, 255, 255), 5.5, 0.95)
    speckles(512, 772, 86, 76, 40, (236, 224, 200), 4.0, 0.8)
    # head: round teal dome, flour-dusted cream face
    circle(322, 566, 42, TEAL_D)                          # ear knobs
    circle(702, 566, 42, TEAL_D)
    circle(322, 566, 22, AMBER)
    circle(702, 566, 22, AMBER)
    ellipse(512, 556, 196, 172, TEAL_D)
    ellipse(512, 546, 196, 172, TEAL)
    ellipse(512, 566, 164, 140, (240, 226, 204))
    ellipse(512, 558, 164, 140, CREAM)
    ellipse(430, 452, 96, 44, TEAL_L, 0.7, -0.35)         # dome shine
    # flour all over the face and dome
    ellipse(512, 418, 138, 34, FLOUR, 0.75)
    ellipse(392, 468, 62, 40, FLOUR, 0.85, -0.4)
    ellipse(640, 462, 56, 38, FLOUR, 0.8, 0.4)
    speckles(512, 520, 150, 118, 150, FLOUR, 5.0, 0.95)
    # little antenna nub, flour-tipped (the board hides anything taller)
    line(512, 396, 512, 372, 11, TEAL_D)
    circle(512, 368, 13, AMBER)
    speckles(512, 366, 11, 11, 8, FLOUR, 3.0, 0.9)
    # ONE glowing eye, squinting with pride (happy arc, amber core)
    circle(512, 540, 96, AMBER, 0.30)
    circle(512, 540, 66, AMBER, 0.30)
    arc = [(428, 566), (462, 522), (512, 506), (562, 522), (596, 566)]
    curve(arc, 34, BROWN)
    curve(arc, 21, AMBER)
    curve([(452, 548), (484, 520), (512, 513), (540, 520), (572, 548)],
          9, (255, 232, 170))
    curve([(446, 478), (512, 458), (578, 478)], 13, BROWN, 0.85)  # raised brow
    # rosy cheeks, one with a flour hand-smudge
    ellipse(408, 618, 40, 26, (244, 150, 128), 0.75)
    ellipse(616, 618, 40, 26, (244, 150, 128), 0.75)
    speckles(616, 612, 34, 20, 26, FLOUR, 4.5, 0.95)
    # small open smile of pure triumph
    ellipse(512, 636, 40, 32, (110, 52, 40))
    ellipse(512, 652, 27, 17, (238, 128, 128))
    rect(482, 608, 542, 626, FLOUR)
    ellipse(512, 612, 30, 10, FLOUR)
    # hands gripping the board edge, fingers over the top
    for hx, hy in ((292, 372), (742, 428)):
        circle(hx, hy, 34, TEAL_D)
        circle(hx, hy, 27, TEAL)
        for dx in (-20, 0, 20):
            circle(hx + dx, hy - 30, 12, TEAL)
            circle(hx + dx, hy - 30, 12, FLOUR, 0.45)
        speckles(hx, hy, 26, 26, 22, FLOUR, 4.0, 0.9)


def props():
    # flour bowl, left of the robot
    ellipse(168, 884, 104, 30, (120, 70, 44))
    poly([(64, 884), (272, 884), (238, 952), (98, 952)], RED)
    ellipse(168, 884, 96, 26, FLOUR)
    ellipse(168, 868, 58, 24, FLOUR)
    speckles(168, 862, 52, 18, 30, (240, 232, 216), 4.0, 0.9)
    # rolling pin, right
    line(772, 946, 952, 912, 44, (214, 164, 108))
    line(772, 946, 952, 912, 30, (230, 186, 130))
    line(738, 954, 776, 945, 20, BROWN)
    line(948, 913, 986, 904, 20, BROWN)
    speckles(862, 928, 84, 16, 36, FLOUR, 4.0, 0.85)
    # spilled flour patches + footprints on the counter
    ellipse(360, 962, 96, 17, FLOUR, 0.42)
    ellipse(660, 972, 112, 18, FLOUR, 0.4)
    ellipse(512, 984, 150, 15, FLOUR, 0.32)
    speckles(512, 956, 330, 34, 130, FLOUR, 4.5, 0.8)


def scene():
    background()
    ellipse(512, 946, 272, 40, (110, 64, 36), 0.45)       # soft shadow
    robot()
    loaf_and_board()
    robot_hands_only()
    props()
    # drifting flour puffs: the moment of triumph, still settling
    puff(196, 452, 62)
    puff(838, 540, 54)
    puff(268, 720, 44, a=0.7)
    puff(776, 748, 48, a=0.7)
    puff(512, 118, 40, a=0.55)
    speckles(512, 470, 430, 380, 170, FLOUR, 3.4, 0.55)


def robot_hands_only():
    """Re-draw grip fingers so they wrap over the board, not under it."""
    for hx, hy in ((292, 372), (742, 428)):
        for dx in (-20, 0, 20):
            circle(hx + dx, hy - 30, 12, TEAL)
            circle(hx + dx, hy - 30, 12, FLOUR, 0.4)


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(1)                                     # Sub filter
        prev = (0, 0, 0)
        for x in range(W):
            i = ((2 * y) * RW + 2 * x) * 3
            j = i + RW * 3
            px = tuple((buf[i + k] + buf[i + 3 + k] +
                        buf[j + k] + buf[j + 3 + k] + 2) // 4
                       for k in range(3))
            raw += bytes(((px[k] - prev[k]) & 0xFF) for k in range(3))
            prev = px

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    scene()
    write_png(os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
