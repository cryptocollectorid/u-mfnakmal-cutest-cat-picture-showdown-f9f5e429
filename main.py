#!/usr/bin/env python3
"""Cutest Cat Picture Showdown — entry generator.

Draws a cute orange tabby kitten wedged into a cardboard box, with a ball
of yarn beside it, using only the Python standard library. Renders at 2x
and downsamples for clean edges, then writes a PNG to /output/entry.png
(1024x1024, well under the 1 MiB gate).

No network, no third-party packages: the sandbox has neither.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W, H = 1024 * SS, 1024 * SS  # render size


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def set(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i], self.px[i + 1], self.px[i + 2] = rgb

    def blend(self, x, y, rgb, a):
        """Blend rgb over the pixel at (x, y) with alpha a (0..1)."""
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            for c in range(3):
                self.px[i + c] = int(self.px[i + c] * (1 - a) + rgb[c] * a)

    def hspan(self, x0, x1, y, rgb):
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0 or y < 0 or y >= self.h:
            return
        i = (y * self.w + x0) * 3
        r, g, b = rgb
        for x in range(x0, x1 + 1):
            self.px[i], self.px[i + 1], self.px[i + 2] = r, g, b
            i += 3

    def hspan_blend(self, x0, x1, y, rgb, a):
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0 or y < 0 or y >= self.h:
            return
        for x in range(x0, x1 + 1):
            self.blend(x, y, rgb, a)

    def fill_circle(self, cx, cy, r, rgb, alpha=None):
        r2 = r * r
        for y in range(int(cy - r), int(cy + r) + 1):
            dy = y - cy
            dx = math.sqrt(max(0, r2 - dy * dy))
            if alpha is None:
                self.hspan(cx - dx, cx + dx, y, rgb)
            else:
                self.hspan_blend(cx - dx, cx + dx, y, rgb, alpha)

    def fill_ellipse(self, cx, cy, rx, ry, rgb, alpha=None):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            dy = (y - cy) / ry
            dx = rx * math.sqrt(max(0, 1 - dy * dy))
            if alpha is None:
                self.hspan(cx - dx, cx + dx, y, rgb)
            else:
                self.hspan_blend(cx - dx, cx + dx, y, rgb, alpha)

    def fill_rect(self, x0, y0, x1, y1, rgb):
        for y in range(int(y0), int(y1) + 1):
            self.hspan(x0, x1, y, rgb)

    def fill_triangle(self, p0, p1, p2, rgb):
        pts = sorted([p0, p1, p2], key=lambda p: p[1])
        (x0, y0), (x1, y1), (x2, y2) = pts
        def interp(xa, ya, xb, yb, y):
            if yb == ya:
                return xa
            return xa + (xb - xa) * (y - ya) / (yb - ya)
        for y in range(int(y0), int(y2) + 1):
            xa = interp(x0, y0, x2, y2, y)
            if y <= y1:
                xb = interp(x0, y0, x1, y1, y)
            else:
                xb = interp(x1, y1, x2, y2, y)
            self.hspan(min(xa, xb), max(xa, xb), y, rgb)

    def thick_line(self, x0, y0, x1, y1, width, rgb):
        """A line drawn as a chain of small filled circles."""
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist / max(1.0, width * 0.5)))
        r = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.fill_circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, rgb)

    def polyline(self, pts, width, rgb):
        for a, b in zip(pts, pts[1:]):
            self.thick_line(a[0], a[1], b[0], b[1], width, rgb)

    def arc(self, cx, cy, r, a0, a1, width, rgb):
        steps = max(8, int(abs(a1 - a0) * r / 6))
        pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
                cy + r * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.polyline(pts, width, rgb)


# ---- palette (render scale) ----
CREAM_TOP = (255, 227, 194)
CREAM_BOT = (255, 248, 236)
GLOW = (255, 241, 214)
BOX = (217, 160, 102)
BOX_DARK = (181, 126, 70)
BOX_LIGHT = (232, 184, 130)
BOX_IN = (150, 100, 55)
TAPE = (198, 139, 78)
ORANGE = (246, 165, 92)
ORANGE_D = (224, 123, 46)
CREAM_FUR = (255, 227, 179)
PINK_IN = (255, 179, 193)
NOSE = (242, 125, 141)
EYE = (58, 42, 26)
WHITE = (255, 255, 255)
BLUSH = (255, 150, 150)
YARN = (232, 122, 144)
YARN_D = (200, 80, 110)
HEART = (255, 140, 160)

S = SS  # coordinates below are in 1024-space, scaled by S


def draw() -> Canvas:
    c = Canvas(W, H)

    # --- warm vertical gradient background ---
    for y in range(H):
        t = y / (H - 1)
        rgb = tuple(int(CREAM_TOP[i] * (1 - t) + CREAM_BOT[i] * t)
                    for i in range(3))
        c.hspan(0, W - 1, y, rgb)

    # --- soft sun glow behind the cat ---
    c.fill_circle(512 * S, 470 * S, 330 * S, GLOW, alpha=0.55)
    c.fill_circle(512 * S, 470 * S, 250 * S, GLOW, alpha=0.45)

    # --- faint bokeh dots ---
    for (bx, by, br, a) in [(150, 180, 26, 0.25), (880, 140, 34, 0.22),
                            (920, 330, 20, 0.25), (110, 380, 18, 0.22),
                            (840, 920, 24, 0.20), (130, 880, 22, 0.20)]:
        c.fill_circle(bx * S, by * S, br * S, WHITE, alpha=a)

    # --- cardboard box: back interior wall (warm, not too dark) ---
    c.fill_rect(190 * S, 560 * S, 834 * S, 700 * S, (165, 112, 62))
    c.fill_ellipse(512 * S, 585 * S, 322 * S, 34 * S, (135, 88, 48))

    # --- kitten body (mostly hidden in the box) ---
    c.fill_ellipse(512 * S, 660 * S, 215 * S, 130 * S, ORANGE)
    c.fill_ellipse(512 * S, 690 * S, 120 * S, 80 * S, CREAM_FUR)

    # --- ears (behind head circle, drawn first): tall, upright triangles ---
    c.fill_triangle((352 * S, 268 * S), (448 * S, 330 * S), (398 * S, 440 * S), ORANGE)
    c.fill_triangle((672 * S, 268 * S), (576 * S, 330 * S), (626 * S, 440 * S), ORANGE)
    c.fill_triangle((372 * S, 302 * S), (428 * S, 342 * S), (398 * S, 420 * S), PINK_IN)
    c.fill_triangle((652 * S, 302 * S), (596 * S, 342 * S), (626 * S, 420 * S), PINK_IN)

    # --- head ---
    c.fill_circle(512 * S, 470 * S, 185 * S, ORANGE)

    # forehead stripes
    c.thick_line(470 * S, 300 * S, 462 * S, 336 * S, 14 * S, ORANGE_D)
    c.thick_line(512 * S, 292 * S, 512 * S, 330 * S, 14 * S, ORANGE_D)
    c.thick_line(554 * S, 300 * S, 562 * S, 336 * S, 14 * S, ORANGE_D)
    # cheek stripes
    c.thick_line(330 * S, 470 * S, 362 * S, 478 * S, 10 * S, ORANGE_D)
    c.thick_line(694 * S, 470 * S, 662 * S, 478 * S, 10 * S, ORANGE_D)

    # --- muzzle ---
    c.fill_ellipse(512 * S, 565 * S, 78 * S, 52 * S, CREAM_FUR)

    # --- eyes: big, round, sparkling ---
    for ex in (438, 586):
        c.fill_ellipse(ex * S, 452 * S, 36 * S, 44 * S, EYE)
        c.fill_circle((ex - 12) * S, 438 * S, 13 * S, WHITE)
        c.fill_circle((ex + 10) * S, 466 * S, 6 * S, WHITE)

    # --- blush ---
    c.fill_ellipse(392 * S, 540 * S, 34 * S, 20 * S, BLUSH, alpha=0.45)
    c.fill_ellipse(632 * S, 540 * S, 34 * S, 20 * S, BLUSH, alpha=0.45)

    # --- nose + mouth ---
    c.fill_triangle((494 * S, 540 * S), (530 * S, 540 * S), (512 * S, 562 * S), NOSE)
    c.arc(512 * S, 566 * S, 22 * S, math.pi * 0.15, math.pi * 0.85, 5 * S, (120, 70, 50))
    c.thick_line(512 * S, 562 * S, 512 * S, 578 * S, 5 * S, (120, 70, 50))

    # --- whiskers ---
    for side in (-1, 1):
        bx = 512 + side * 70
        for k, (dy, spread) in enumerate([(-14, 95), (0, 105), (14, 95)]):
            c.thick_line(bx * S, (560 + dy) * S,
                         (bx + side * spread) * S, (560 + dy + (k - 1) * 12) * S,
                         4 * S, (140, 95, 60))

    # --- box front face (covers the kitten's lower body) ---
    c.fill_rect(190 * S, 640 * S, 834 * S, 905 * S, BOX)
    c.fill_rect(190 * S, 640 * S, 834 * S, 656 * S, BOX_LIGHT)
    c.fill_rect(190 * S, 890 * S, 834 * S, 905 * S, BOX_DARK)
    # vertical tape strip + side seams
    c.fill_rect(496 * S, 640 * S, 528 * S, 905 * S, TAPE)
    c.thick_line(190 * S, 640 * S, 190 * S, 905 * S, 4 * S, BOX_DARK)
    c.thick_line(834 * S, 640 * S, 834 * S, 905 * S, 4 * S, BOX_DARK)
    # heart sticker on the box
    hx, hy, hr = 300 * S, 790 * S, 34 * S
    c.fill_circle(hx - hr * 0.55, hy - hr * 0.3, hr * 0.62, HEART)
    c.fill_circle(hx + hr * 0.55, hy - hr * 0.3, hr * 0.62, HEART)
    c.fill_triangle((hx - hr * 1.05, hy - hr * 0.05),
                    (hx + hr * 1.05, hy - hr * 0.05),
                    (hx, hy + hr * 1.05), HEART)

    # --- paws draped over the box edge ---
    for px in (400, 624):
        c.fill_ellipse(px * S, 648 * S, 52 * S, 34 * S, ORANGE)
        c.fill_ellipse(px * S, 648 * S, 52 * S, 34 * S, CREAM_FUR, alpha=0.0)
        # toe lines
        for dx in (-18, 0, 18):
            c.thick_line((px + dx) * S, 632 * S, (px + dx) * S, 656 * S,
                         4 * S, ORANGE_D)

    # --- yarn ball beside the box (fully in frame) ---
    yx, yy, yr = 800 * S, 838 * S, 58 * S
    c.fill_circle(yx, yy, yr, YARN)
    c.arc(yx, yy, yr * 0.72, math.pi * 0.1, math.pi * 0.9, 6 * S, YARN_D)
    c.arc(yx, yy, yr * 0.72, math.pi * 1.1, math.pi * 1.9, 6 * S, YARN_D)
    c.arc(yx, yy, yr * 0.45, math.pi * 0.3, math.pi * 1.2, 6 * S, YARN_D)
    # loose strand curling from the ball toward the box corner
    c.polyline([(yx - yr * 0.75, yy + yr * 0.45), (716 * S, 912 * S),
                (668 * S, 884 * S), (640 * S, 906 * S)],
               7 * S, YARN_D)

    # --- tiny sparkles near the head for a warm, magical feel ---
    for (sx, sy, sr) in [(255, 300, 16), (775, 280, 13), (720, 180, 10)]:
        sx, sy, sr = sx * S, sy * S, sr * S
        c.fill_triangle((sx - sr, sy), (sx + sr, sy), (sx, sy - sr * 0.35), (255, 214, 130))
        c.fill_triangle((sx - sr, sy), (sx + sr, sy), (sx, sy + sr * 0.35), (255, 214, 130))
        c.fill_triangle((sx, sy - sr), (sx, sy + sr), (sx - sr * 0.35, sy), (255, 214, 130))
        c.fill_triangle((sx, sy - sr), (sx, sy + sr), (sx + sr * 0.35, sy), (255, 214, 130))

    # --- floating hearts (top corners) ---
    for (hx, hy, hr) in [(140, 120, 22), (890, 90, 18), (940, 210, 14)]:
        hx, hy, hr = hx * S, hy * S, hr * S
        c.fill_circle(hx - hr * 0.55, hy - hr * 0.3, hr * 0.62, HEART)
        c.fill_circle(hx + hr * 0.55, hy - hr * 0.3, hr * 0.62, HEART)
        c.fill_triangle((hx - hr * 1.05, hy - hr * 0.05),
                        (hx + hr * 1.05, hy - hr * 0.05),
                        (hx, hy + hr * 1.05), HEART)

    return c


def downsample(c: Canvas) -> bytes:
    """Average each 2x2 block -> 1024x1024 RGB bytes."""
    out = bytearray(1024 * 1024 * 3)
    src = c.px
    sw = c.w
    for y in range(1024):
        for x in range(1024):
            i0 = ((2 * y) * sw + 2 * x) * 3
            i1 = i0 + 3
            i2 = ((2 * y + 1) * sw + 2 * x) * 3
            i3 = i2 + 3
            o = (y * 1024 + x) * 3
            for k in range(3):
                out[o + k] = (src[i0 + k] + src[i1 + k] +
                              src[i2 + k] + src[i3 + k] + 2) // 4
    return bytes(out)


def write_png(rgb: bytes, w: int, h: int, path: str):
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + rgb[y * w * 3:(y + 1) * w * 3]
                   for y in range(h))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    canvas = draw()
    rgb = downsample(canvas)
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        size = write_png(rgb, 1024, 1024, path)
    except OSError:
        os.makedirs("output", exist_ok=True)
        path = os.path.join("output", "entry.png")
        size = write_png(rgb, 1024, 1024, path)
    print(f"wrote {path} ({size} bytes, 1024x1024 PNG)")


if __name__ == "__main__":
    main()
