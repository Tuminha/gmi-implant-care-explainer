#!/usr/bin/env python3
"""Join the approved shots into one 1080p video with labels, a disclaimer line and an end card.

Usage: python3 make_video.py out.mp4 [narration.mp3] [--vertical]
Needs PyMuPDF (pip install pymupdf) to draw the text, and ffmpeg.
Text is added here, never by the image or video models, so spelling and placement are always right.
The text is drawn as transparent pictures and laid over the video, so ffmpeg needs no text filter.
"""
import subprocess
import sys
from pathlib import Path

import pymupdf as fitz

FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
INK = (0x1f / 255, 0x2d / 255, 0x3d / 255)
W, H = 1920, 1080
LABELS = ["Healthy implant", "Plaque", "Peri-implant mucositis", "Peri-implantitis", "Treatment",
          "Cleaning at home", "Check-up", "Professional cleaning"]
SHOTS = [(f"clips/code/shot-{i}.mp4", label) for i, label in enumerate(LABELS, 1)]
END_SECONDS = 4
DISCLAIMER = "General education, not personal medical advice."
END_LINES = [("Ask your dentist or hygienist about your implant.", 54, FONT_BOLD, 470),
             ("Made with GPT Image 2.5 and Kling on GMI Cloud.", 38, FONT, 560),
             ("Sponsored by GMI Cloud  ·  @gmi_cloud  ·  #GMICloud #GMIStudio", 32, FONT, 625),
             (DISCLAIMER, 30, FONT, 720)]
# Vertical 9:16 version for Reels and Shorts
SHOTS_VERTICAL = [(f"clips/code-vertical/shot-{i}.mp4", label) for i, label in enumerate(LABELS, 1)]
END_LINES_VERTICAL = [("Ask your dentist or hygienist", 56, FONT_BOLD, 800),
                      ("about your implant.", 56, FONT_BOLD, 875),
                      ("Made with GPT Image 2.5 and Kling", 40, FONT, 990),
                      ("on GMI Cloud.", 40, FONT, 1045),
                      ("Sponsored by GMI Cloud", 34, FONT, 1150),
                      ("@gmi_cloud  ·  #GMICloud #GMIStudio", 34, FONT, 1200),
                      (DISCLAIMER, 30, FONT, 1320)]
TEXT_DIR = Path("build/text")


def text_card(path, items, background=None, size_wh=(W, H)):
    """Draw text items onto a picture of size_wh. items: (text, size, font, x or 'center', baseline y, box)."""
    W, H = size_wh
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)
    shape = page.new_shape()
    if background:
        shape.draw_rect(page.rect)
        shape.finish(color=None, fill=background)
    for text, size, font, x, y, box in items:
        width = fitz.Font(fontfile=font).text_length(text, fontsize=size)
        left = (W - width) / 2 if x == "center" else x
        if box:
            pad = size * 0.45
            shape.draw_rect(fitz.Rect(left - pad, y - size * 0.95 - pad / 2, left + width + pad, y + size * 0.3 + pad / 2), radius=0.25)
            shape.finish(color=None, fill=(1, 1, 1), fill_opacity=box)
    shape.commit()
    for text, size, font, x, y, box in items:
        width = fitz.Font(fontfile=font).text_length(text, fontsize=size)
        left = (W - width) / 2 if x == "center" else x
        page.insert_text((left, y), text, fontsize=size, fontname="F" + str(abs(hash(font)) % 1000), fontfile=font, color=INK)
    page.get_pixmap(dpi=72, alpha=background is None).save(path)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    preview = "--preview" in sys.argv   # adds the word PREVIEW to every shot
    out = args[0]
    narration = args[1] if len(args) > 1 else None
    if "--vertical" in sys.argv:
        # text stays clear of the app buttons at the top and bottom of a phone screen
        W, H, shots, end_lines, label_xy, bottom, tag = 1080, 1920, SHOTS_VERTICAL, END_LINES_VERTICAL, (70, 260), 260, "v"
    else:
        W, H, shots, end_lines, label_xy, bottom, tag = 1920, 1080, SHOTS, END_LINES, (100, 150), 70, "p" if preview else "h"
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    inputs, parts = [], []
    for i, (path, label) in enumerate(shots):
        card = TEXT_DIR / f"label-{tag}-{i + 1:02d}.png"
        text_card(card, [(label, 54, FONT_BOLD, label_xy[0], label_xy[1], 0.88),
                         (DISCLAIMER, 30, FONT, "center", H - bottom, 0.78)]
                        + ([("PREVIEW, NO SOUND", 34, FONT_BOLD, 1480, 150, 0.88)] if preview else []), size_wh=(W, H))
        inputs += ["-i", path, "-i", str(card)]
        v, t = 2 * i, 2 * i + 1
        parts.append(f"[{v}:v]scale={W}:{H}:flags=lanczos,fps=24,setsar=1[b{i}];"
                     f"[b{i}][{t}:v]overlay=0:0,format=yuv420p[v{i}]")
    end_card = TEXT_DIR / f"end-card-{tag}.png"
    text_card(end_card, [(t, s, f, "center", y, None) for t, s, f, y in end_lines],
              background=(0xdf / 255, 0xe7 / 255, 0xee / 255), size_wh=(W, H))
    SHOTS_USED = shots
    n = 2 * len(shots)
    inputs += ["-loop", "1", "-t", str(END_SECONDS), "-framerate", "24", "-i", str(end_card)]
    parts.append(f"[{n}:v]scale={W}:{H},fps=24,setsar=1,format=yuv420p[vend]")
    labels = "".join(f"[v{i}]" for i in range(len(SHOTS_USED))) + "[vend]"
    parts.append(f"{labels}concat=n={len(SHOTS_USED) + 1}:v=1:a=0[vout]")
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs]
    if narration:
        cmd += ["-i", narration]
    cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]"]
    if narration:
        # pad the voice with silence so the video is never cut when the voice ends first
        cmd += ["-map", f"{n + 1}:a", "-af", "apad", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-c:v", "libx264", "-crf", "18", "-preset", "slow", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    print("saved", out)


if __name__ == "__main__":
    main()
