#!/usr/bin/env python3
"""Make the AI pictures match each other, without any new AI call.

1. Move each picture by the few pixels it slipped against picture 1.
2. Match its colours to picture 1 (the background got bluer with every edit).
3. Put the implant and its connector from picture 1 back, pixel for pixel, so they never change.
Reads stills/raw/frame-NN.png, writes stills/frame-NN.png.
Usage: uv run --with pillow --with numpy python finish_stills.py
"""
import numpy as np
from PIL import Image, ImageFilter

BOXES = {"bg": (60, 60, 500, 500), "bone": (800, 1000, 1100, 1150), "crown": (1200, 290, 1400, 370),
         "connector": (1230, 580, 1330, 640), "implant": (1230, 700, 1330, 1000), "gum": (760, 700, 790, 712)}
BRUSH_DOWN = 24  # pixels
METAL = (1160, 553, 1400, 1118)  # box around connector and implant in picture 1


def load(i):
    return np.asarray(Image.open(f"stills/raw/frame-{i:02d}.png").convert("RGB")).astype(float)


def medians(a, boxes):
    return np.array([np.median(a[y0:y1, x0:x1].reshape(-1, 3), axis=0) for x0, y0, x1, y1 in boxes])


master = load(1)
x0, y0, x1, y1 = METAL
box = master[y0:y1, x0:x1]
grey = (box.max(2) - box.min(2)) < 20
mask = np.zeros(master.shape[:2], np.uint8)
for row in range(grey.shape[0]):  # fill each row from the first to the last grey pixel
    hit = np.flatnonzero(grey[row])
    if hit.size > 60:
        mask[y0 + row, x0 + hit[0]:x0 + hit[-1] + 1] = 255
mask = Image.fromarray(mask).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))
metal = np.asarray(mask).astype(float)[..., None] / 255

Image.fromarray(master.astype(np.uint8)).save("stills/frame-01.png")
ref = master.mean(2)[640:1130, 1150:1410]
for i in (2, 3, 4, 5, 6, 8):
    a = load(i)
    grey_a = a.mean(2)
    _, dx, dy = min((np.abs(grey_a[640 + dy:1130 + dy, 1150 + dx:1410 + dx] - ref).mean(), dx, dy)
                    for dx in range(-8, 9) for dy in range(-8, 9))
    a = np.roll(a, (-dy, -dx), axis=(0, 1))
    src, dst = medians(a, BOXES.values()), medians(master, BOXES.values())
    fit, *_ = np.linalg.lstsq(np.c_[src, np.ones(len(src))], dst, rcond=None)
    a = np.clip(a @ fit[:3] + fit[3], 0, 255)
    if i == 5:  # healed gum: bring the strong pink down to the pale pink of picture 1
        extra = np.clip(a[..., 0] - a[..., 1] - 58, 0, None)
        a[..., 1] += 0.75 * extra
        a[..., 2] += 0.70 * extra
    if i == 6:  # the brush sat a little too high: lower only the brush, so it touches the gum edge
        band = np.zeros(a.shape[:2], bool)
        band[360:515, 350:900] = True    # handle and bare wire
        band[388:487, 900:1700] = True   # bristles, without the gum edge below them
        diff = np.where(band, np.abs(a - master).max(2), 0)
        brush = Image.fromarray(((diff > 14) * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3))
        brush = brush.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.2))
        cover = np.roll(np.asarray(brush).astype(float)[..., None] / 255, BRUSH_DOWN, axis=0)
        a = master * (1 - cover) + np.roll(a, BRUSH_DOWN, axis=0) * cover
    a = a * (1 - metal) + master * metal
    Image.fromarray(a.round().astype(np.uint8)).save(f"stills/frame-{i:02d}.png")
    left = np.abs(medians(a, BOXES.values()) - dst).max()
    print(f"picture {i}: moved ({-dx}, {-dy}) px, largest colour difference left {left:.1f} of 255")
