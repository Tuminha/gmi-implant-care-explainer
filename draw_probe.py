#!/usr/bin/env python3
"""Draw a periodontal probe onto picture 1, giving picture 7 (the check-up).

Drawn in code because an image model gets the depth and the markings wrong.
- working end: 0.5 mm wide, thin lines every millimetre, dark bands at 4-5, 9-10 and 14-15 mm;
- it follows the crown into the shallow groove and stops beside the connector, above the bone.
Scale: the implant is taken as 4.1 mm wide over its threads.
Usage: uv run --with pymupdf python draw_probe.py stills/frame-01.png stills/frame-07.png
"""
import math
import sys
import pymupdf as fitz

SRC, OUT = sys.argv[1], sys.argv[2]
TIP = (1391.0, 590.0)        # beside the connector, above the bone (pixels)
ENTRY = (1472.0, 498.0)      # gum margin, where the probe enters the groove
PX_PER_MM = 50.0             # 4.1 mm implant drawn 205 px wide
WORKING_MM = 16.0            # straight working end, from the tip to the bend
BEND_DEG = 35.0              # bend away from the tooth
SHANK_MM = 11.0
CONE_MM = 3.0
TIP_W, SHANK_W, HANDLE_W = 0.5, 2.0, 6.0   # widths in mm

STEEL = (0.68, 0.71, 0.75)
DARK_STEEL = (0.52, 0.55, 0.60)
EDGE = (0.38, 0.40, 0.44)
SHINE = (0.90, 0.92, 0.94)
INK = (0.15, 0.15, 0.18)

pix = fitz.Pixmap(SRC)
W, H = pix.width, pix.height
doc = fitz.open()
page = doc.new_page(width=W, height=H)
page.insert_image(fitz.Rect(0, 0, W, H), filename=SRC)


def unit(vx, vy):
    length = math.hypot(vx, vy)
    return vx / length, vy / length


u = unit(ENTRY[0] - TIP[0], ENTRY[1] - TIP[1])          # working end, from the tip upwards
angle = math.radians(BEND_DEG)                          # rotate clockwise = away from the tooth (to the right)
v = (u[0] * math.cos(angle) - u[1] * math.sin(angle), u[0] * math.sin(angle) + u[1] * math.cos(angle))


def normal(d):
    return -d[1], d[0]


def point(origin, d, mm, side_px=0.0):
    n = normal(d)
    return fitz.Point(origin[0] + d[0] * mm * PX_PER_MM + n[0] * side_px,
                      origin[1] + d[1] * mm * PX_PER_MM + n[1] * side_px)


def band(origin, d, mm_a, w_a, mm_b, w_b):
    """Quadrilateral along direction d from mm_a (width w_a mm) to mm_b (width w_b mm)."""
    ha, hb = w_a * PX_PER_MM / 2, w_b * PX_PER_MM / 2
    return [point(origin, d, mm_a, -ha), point(origin, d, mm_b, -hb),
            point(origin, d, mm_b, hb), point(origin, d, mm_a, ha)]


shape = page.new_shape()


def fill(poly, color, edge=EDGE, edge_w=2.2):
    shape.draw_polyline(poly + [poly[0]])
    shape.finish(color=edge, fill=color, width=edge_w, closePath=True)


bend = point(TIP, u, WORKING_MM)
bend_xy = (bend.x, bend.y)
long_mm = 80.0  # long enough to leave the picture at the top

# handle and cone first (behind), then shank, then working end
fill(band(bend_xy, v, SHANK_MM + CONE_MM, HANDLE_W, long_mm, HANDLE_W), STEEL)
fill(band(bend_xy, v, SHANK_MM, SHANK_W, SHANK_MM + CONE_MM, HANDLE_W), STEEL)
fill(band(bend_xy, v, 0.0, TIP_W, SHANK_MM, SHANK_W), STEEL)
shape.draw_circle(bend, TIP_W * PX_PER_MM / 2)       # smooth the bend
shape.finish(color=None, fill=STEEL)
fill(band(TIP, u, 0.0, TIP_W, WORKING_MM, TIP_W), STEEL)
shape.draw_circle(point(TIP, u, 0.0), TIP_W * PX_PER_MM / 2 + 1.1)   # rounded tip
shape.finish(color=EDGE, fill=STEEL, width=2.2)
fill(band(TIP, u, 0.08, TIP_W * 0.92, WORKING_MM, TIP_W * 0.92), STEEL, edge=STEEL, edge_w=0.1)

# shading: a darker strip on the far side and a light shine line on the near side
for origin, d, a, b, wa, wb in ((bend_xy, v, SHANK_MM + CONE_MM, long_mm, HANDLE_W, HANDLE_W),):
    ha, hb = wa * PX_PER_MM / 2, wb * PX_PER_MM / 2
    fill([point(origin, d, a, ha * 0.45), point(origin, d, b, hb * 0.45),
          point(origin, d, b, hb * 0.95), point(origin, d, a, ha * 0.95)], DARK_STEEL, edge=DARK_STEEL, edge_w=0.1)
shape.draw_line(point(TIP, u, 0.5, -3.5), point(TIP, u, WORKING_MM, -3.5))
shape.finish(color=SHINE, width=3)
shape.draw_line(point(bend_xy, v, 0.6, -6), point(bend_xy, v, SHANK_MM, -0.55 * SHANK_W * PX_PER_MM / 2 - 4))
shape.finish(color=SHINE, width=3)
shape.draw_line(point(bend_xy, v, SHANK_MM + CONE_MM + 0.5, -HANDLE_W * PX_PER_MM * 0.3),
                point(bend_xy, v, long_mm, -HANDLE_W * PX_PER_MM * 0.3))
shape.finish(color=SHINE, width=6)

# fine grip lines on the handle
mm = SHANK_MM + CONE_MM + 1.5
while mm < long_mm:
    half = HANDLE_W * PX_PER_MM / 2 - 4
    shape.draw_line(point(bend_xy, v, mm, -half), point(bend_xy, v, mm, half))
    shape.finish(color=EDGE, width=1.6)
    mm += 0.9

# millimetre markings on the working end: thin lines every mm, dark bands at 4-5, 9-10, 14-15 mm
half = TIP_W * PX_PER_MM / 2
for m in range(1, 16):
    if m in (5, 10, 15):
        continue
    shape.draw_line(point(TIP, u, m, -half), point(TIP, u, m, half))
    shape.finish(color=INK, width=2.2)
for start in (4, 9, 14):
    fill(band(TIP, u, start, TIP_W, start + 1, TIP_W), INK, edge=INK, edge_w=0.5)

shape.commit()
page.get_pixmap(dpi=72).save(OUT)
print("saved", OUT, W, H, "| tip depth below the gum margin:",
      round(math.hypot(ENTRY[0] - TIP[0], ENTRY[1] - TIP[1]) / PX_PER_MM, 1), "mm")
