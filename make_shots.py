#!/usr/bin/env python3
"""Build the 8 shots from the approved pictures. The camera, the brush, the probe and the curette move in code.

Shots 3, 4 and 5 (gum turns red, bone goes down, gum calms) come from Kling with a start and an end picture.
Their colours are matched to the approved pictures, and crown and metal are pasted back.
Usage: uv run --with pillow --with numpy python make_shots.py inputs   (start and end pictures for Kling)
       uv run --with pillow --with numpy python make_shots.py shots    (clips/code/shot-N.mp4)
       uv run --with pillow --with numpy python make_shots.py shots --vertical   (clips/code-vertical/shot-N.mp4)
The vertical version uses the same pictures and clips. Plain blue is added above and below, then a tall camera view is cut out.
"""
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

VERTICAL = "--vertical" in sys.argv
W, CLIP_H, FPS = 1920, 1080, 24
TOP, BOTTOM = (640, 680) if VERTICAL else (0, 0)  # extra rows above and below the close view, for the tall camera view
H = TOP + CLIP_H + BOTTOM
INNER = slice(TOP, TOP + CLIP_H)                 # the rows that the Kling clips cover
ZOOM, CENTRE = 1.3, (1280, 690)                 # close view on implant and gum, in picture pixels
SECONDS = [6.5, 6.9, 10.9, 6.8, 5.8, 7.4, 5.6, 6.1]  # voice line plus a short rest
# Tall camera views in picture pixels: centre x, centre y, width. Height follows from 9:16.
CLOSE, WIDE, BRUSH, TOOL = (1280, 640, 810), (1280, 690, 1250), (1055, 690, 1330), (1330, 640, 940)


def view(zoom):
    w, h = 2560 / zoom, 1440 / zoom
    f = (zoom - 1) / (ZOOM - 1)                  # 0 = whole picture, 1 = close view
    cx, cy = 1280 + f * (CENTRE[0] - 1280), 720 + f * (CENTRE[1] - 720)
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def still(i):
    return Image.open(f"stills/frame-{i:02d}.png").convert("RGB")


def to_raster(im):
    """The close view as a 1920 wide picture; in the vertical version with more plain blue above and below."""
    x0, y0, x1, y1 = view(ZOOM)
    if VERTICAL:
        a, pad = np.asarray(im), 760
        rest = ((0, 0),) * (a.ndim - 1)
        # mirrored plain background; the outer 16 rows of the pictures are darker and would show as lines
        above = np.pad(a[16:150], ((pad + 16, 0),) + rest, mode="symmetric")
        below = np.pad(a[1310:1424], ((0, pad + 16),) + rest, mode="symmetric")
        im = Image.fromarray(np.concatenate([above, a[150:1310], below]))
        step = (x1 - x0) / W
        y0, y1 = y0 + pad - TOP * step, y1 + pad + BOTTOM * step
    return im.resize((W, H), Image.LANCZOS, box=(x0, y0, x1, y1))


def close(im):
    return np.asarray(to_raster(im)).astype(np.float32)


def camera(raster, where):
    """Cut the tall 1080 x 1920 view out of the raster."""
    x0, y0, x1, _ = view(ZOOM)
    cx, cy, w = where
    k, h = W / (x1 - x0), w * 16 / 9
    left, top = (cx - w / 2 - x0) * k, (cy - h / 2 - y0) * k + TOP
    return Image.fromarray(np.asarray(raster).clip(0, 255).astype(np.uint8)).resize(
        (1080, 1920), Image.LANCZOS, box=(left, top, left + w * k, top + h * k))


def between(a, b, x):
    return tuple(p + (q - p) * ease(x) for p, q in zip(a, b))


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def shifted(a, dx, dy):
    return np.asarray(Image.fromarray(a.clip(0, 255).astype(np.uint8)).transform(
        (W, H), Image.AFFINE, (1, 0, -dx, 0, 1, -dy), Image.BICUBIC)).astype(np.float32)


def layer(with_tool, without, keep):
    """Cut a tool out of an approved picture: the pixels that differ from the same picture without it."""
    gum = with_tool[..., 0] - with_tool[..., 1] > 22     # never carry pink gum along with the tool
    diff = np.where(keep & ~gum, np.abs(with_tool - without).max(2), 0)
    m = Image.fromarray(((diff > 12) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
    return np.asarray(m).astype(np.float32)


def metal_layer(pic, keep):
    """Cut the steel instrument out by its colour: grey, darker than the crown, less blue than the background."""
    grey = (pic.max(2) - pic.min(2) < 24) & (pic.min(2) < 226) & keep
    m = Image.fromarray((grey * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(5))
    m = m.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(0.8))
    return np.asarray(m).astype(np.float32)


def over(base, tool, mask, dx, dy):
    m = shifted(mask, dx, dy)[..., None] / 255
    return base * (1 - m) + shifted(tool, dx, dy) * m


def metal_mask():
    """Connector and implant in picture 1, in the close view. They are pasted over every Kling frame."""
    a = np.asarray(still(1)).astype(float)
    x0, y0, x1, y1 = 1160, 553, 1400, 1118
    grey = (a[y0:y1, x0:x1].max(2) - a[y0:y1, x0:x1].min(2)) < 20
    m = np.zeros(a.shape[:2], np.uint8)
    for row in range(grey.shape[0]):
        hit = np.flatnonzero(grey[row])
        if hit.size > 60:
            m[y0 + row, x0 + hit[0]:x0 + hit[-1] + 1] = 255
    m = to_raster(Image.fromarray(m).filter(ImageFilter.MinFilter(3)))
    return np.asarray(m.filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32)[..., None] / 255


def colour_fit(src, dst, same):
    """The colour change that turns src into dst, measured only where nothing should change (same)."""
    s, d = src[::8, ::8][same], dst[::8, ::8][same]
    fit, *_ = np.linalg.lstsq(np.c_[s, np.ones(len(s))], d, rcond=None)
    return fit.astype(np.float32)


class Clip:
    """A Kling clip with its colours matched to the approved start and end picture, and the metal locked."""

    def __init__(self, path, start, end, metal, healthy):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={W}:{CLIP_H}:flags=lanczos", "-f",
                              "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        self.f = np.frombuffer(raw, np.uint8).reshape(-1, CLIP_H, W, 3)
        self.start, self.end, self.metal, self.healthy = start, end, metal, healthy
        self.same = np.abs(start - end).max(2)[INNER][::8, ::8] < 10       # background, crown, outer gum, deep bone
        white = Image.fromarray(((np.minimum(start, end).min(2) > 228) * 255).astype(np.uint8))   # inside of the crown
        self.crown = np.asarray(white.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(4))).astype(np.float32)[..., None] / 255
        self.seconds = len(self.f) / FPS
        rows = np.arange(CLIP_H)                                    # soft join to the blue above and below
        self.join = np.clip(np.minimum(rows, rows[::-1]) / 40, 0, 1).astype(np.float32)[:, None, None]

    def at(self, t):
        if t <= 0:
            return self.start
        if t >= self.seconds:
            return self.end
        k = min(len(self.f) - 1, round(t * FPS))
        a = self.f[k].astype(np.float32)
        still_now = self.start + (self.end - self.start) * (k / (len(self.f) - 1))
        fit = colour_fit(a, still_now[INNER], self.same)
        a = (a @ fit[:3] + fit[3]).clip(0, 255)
        if VERTICAL:
            tall = still_now.copy()
            tall[INNER] += (a - still_now[INNER]) * self.join
            a = tall
        a = a * (1 - self.crown) + still_now * self.crown
        a = a * (1 - self.metal) + self.healthy * self.metal
        a = self.start + (a - self.start) * ease(t / 0.35)                     # from the approved picture
        return a + (self.end - a) * ease((t - self.seconds + 0.5) / 0.5)       # back to the approved picture


def write(path, seconds, frame, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", size,
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(path)],
                         stdin=subprocess.PIPE)
    n = round(seconds * FPS)
    for k in range(n):
        p.stdin.write(np.asarray(frame(k / FPS)).clip(0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit(f"ffmpeg failed on {path}")
    print("saved", path, f"{seconds} s", flush=True)


def main():
    pics = {i: still(i) for i in range(1, 9)}
    c = {i: close(p) for i, p in pics.items()}
    if sys.argv[1] == "inputs":
        Path("clip-inputs").mkdir(exist_ok=True)
        for i in (2, 3, 4, 5):
            pics[i].resize((W, H), Image.LANCZOS, box=view(ZOOM)).save(f"clip-inputs/frame-{i:02d}.jpg", quality=95)
        return print("saved clip-inputs for pictures 2, 3, 4 and 5")

    yy, xx = np.mgrid[0:H, 0:W]
    fade = lambda a, b, x: a + (b - a) * ease(x)
    out = Path("clips/code-vertical" if VERTICAL else "clips/code")
    only = [int(x) for x in sys.argv[2:] if x.isdigit()] or range(1, 9)

    def s1(t):  # slow push-in
        if VERTICAL:
            return c[1]
        z = 1 + (ZOOM - 1) * ease(t / (SECONDS[0] - 0.4))
        return pics[1].resize((W, H), Image.LANCZOS, box=view(z))

    plain = np.zeros((H, W, 3), np.float32) + np.median(c[1][INNER][40:300, 40:300].reshape(-1, 3), axis=0)
    brush = layer(c[6], c[1], np.ones((H, W), bool))
    probe = layer(c[7], c[1], np.ones((H, W), bool))
    gx, gy = (1472 - 1391), (498 - 590)          # direction of the probe, from its tip upwards
    g = math.hypot(gx, gy)
    tool8 = metal_layer(c[8], (xx > 1128) & (yy < TOP + CLIP_H * 0.37))
    right = np.clip((xx - 960) / 40.0, 0, 1)[..., None]

    def s6(t):  # brush comes in from the left, then moves gently to and fro
        x = -1500 * (1 - ease((t - 0.6) / 1.6)) + (26 * math.sin(2 * math.pi * 0.7 * (t - 2.2)) if t > 2.2 else 0)
        return over(fade(plain, c[1], t / 0.5), c[6], brush, x, 0)

    metal = metal_mask()

    def change(shot, a, b, begin):  # the Kling clip, or a slow fade while there is no clip
        path = Path(f"clips/kling/shot-{shot}.mp4")
        if not path.exists():
            return lambda t: fade(c[a], c[b], (t - begin) / 4)
        clip = Clip(path, c[a], c[b], metal, c[1])
        return lambda t: clip.at(t - begin)

    calm = change(5, 4, 5, 0.1) if 5 in only else None

    def s5(t):  # ends on plain blue: a fade straight to the healthy implant would look like bone growing back
        return fade(calm(t), plain, (t - SECONDS[4] + 0.5) / 0.5)

    def s7(t):  # probe slides down along the crown and stops
        d = 620 * (1 - ease((t - 0.3) / 2.2))
        return over(c[1], c[7], probe, d * gx / g, d * gy / g)

    def s8(t):  # plaque is back, the instrument cleans the right side, then the camera pulls back
        base = fade(c[1], c[2], t / 0.6)
        base = base * (1 - right) + fade(base, c[1], (t - 2.2) / 1.8) * right
        d = 700 * (1 - ease((t - 0.5) / 1.5))
        stroke = 7 * math.sin(2 * math.pi * 1.0 * (t - 2.0)) if 2.0 < t < 5.0 else 0
        return over(base, c[8], tool8, d * 0.78 + stroke * 0.3, -d * 0.62 + stroke)

    shots = {1: s1, 2: lambda t: fade(c[1], c[2], (t - 0.8) / 2.5), 3: change(3, 2, 3, 0.8) if 3 in only else None,
             4: change(4, 3, 4, 0.3) if 4 in only else None, 5: s5, 6: s6, 7: s7, 8: s8}
    views = {1: lambda t: between(WIDE, CLOSE, t / (SECONDS[0] - 0.4)), 6: lambda t: BRUSH,   # the brush needs a wider view
             7: lambda t: between(BRUSH, CLOSE, (t - 0.2) / 2.4), 8: lambda t: between(CLOSE, TOOL, (t - 0.3) / 1.8)}
    for i in only:
        if VERTICAL:
            where = views.get(i, lambda t: CLOSE)
            write(out / f"shot-{i}.mp4", SECONDS[i - 1], lambda t: camera(shots[i](t), where(t)), "1080x1920")
        else:
            write(out / f"shot-{i}.mp4", SECONDS[i - 1], shots[i], f"{W}x{H}")


if __name__ == "__main__":
    main()
