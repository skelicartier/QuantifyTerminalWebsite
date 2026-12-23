#!/usr/bin/env python3
"""Draw the two files behind the site's dark grainy ground.

    python3 tools/build-ground.py

The ground is the console sign-in's: broad, soft fields of grey light on near-black under fine
grain, with no hue. It is still here (no animation), so it is two small files and some CSS:

- Public/ground-fields-v1.webp: the fields alone, drawn with the console's own noise (smooth
  value noise bent through itself) at a quarter of the size they are shown at. They have no
  fine detail, so the browser's smooth scaling loses nothing. One CSS pixel of the page is a
  quarter of a pixel here: the file stands for an area 3200 x 1800 CSS pixels wide.
- Public/ground-grain-v1.png: a tile of white and black specks, drawn at two pixels per CSS
  pixel. The stylesheet lays it twice at sizes that do not divide into each other (128px and
  181px), so the pattern never lines up with itself and no repeat or seam can be seen.

Both files are written from fixed seeds, so running this again gives the same bytes.
"""
import os

import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

# The area the fields stand for, in CSS pixels, and the file's scale.
AREA = (3200, 1800)
SCALE = 4
# The height, in CSS pixels, that one unit of the console's noise is measured against: its
# window. The fields come out the same size on the page as they are on the sign-in screen.
UNIT = 1000.0
# Where in the console's drift the still frame is taken (its START), in noise units.
T = 61.5
# The ground's own black, and the brightest the light gets, as shares of white.
BLACK = 0.012
PEAK = 0.175


def fract(x):
    return x - np.floor(x)


def hash2(px, py):
    """The console's hash (a float port of its GLSL), 0 to 1."""
    qx, qy, qz = fract(px * 0.1031), fract(py * 0.1031), fract(px * 0.1031)
    d = qx * (qy + 33.33) + qy * (qz + 33.33) + qz * (qx + 33.33)
    qx, qy, qz = qx + d, qy + d, qz + d
    return fract((qx + qy) * qz)


def noise(px, py):
    ix, iy = np.floor(px), np.floor(py)
    fx, fy = px - ix, py - iy
    ux, uy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = hash2(ix, iy)
    b = hash2(ix + 1, iy)
    c = hash2(ix, iy + 1)
    d = hash2(ix + 1, iy + 1)
    return (a + (b - a) * ux) * (1 - uy) + (c + (d - c) * ux) * uy


def soft(px, py):
    s, a = 0.0, 0.5
    for _ in range(3):
        s = s + a * noise(px, py)
        px, py = 1.6 * px - 1.2 * py, 1.2 * px + 1.6 * py
        a *= 0.5
    return s / 0.875


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def fields():
    w, h = AREA[0] // SCALE, AREA[1] // SCALE
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float64)
    # CSS pixels from the area's centre, in units of the console's window height.
    px = ((xs + 0.5) * SCALE - AREA[0] / 2) / UNIT
    py = (AREA[1] / 2 - (ys + 0.5) * SCALE) / UNIT
    stx, sty = px * 0.52 + 3.1, py * 0.74 + 7.4
    wx, wy = T, T * 0.22
    qx = soft(stx + wx * 0.55, sty + wy * 0.55)
    qy = soft(stx + 5.2 - wx * 0.3, sty + 1.3 - wy * 0.3)
    v = soft(stx + 1.25 * qx + wx * 0.4, sty + 1.25 * qy - wy)
    s = smoothstep(0.38, 0.84, v)
    light = s * s * (3 - 2 * s)
    value = BLACK + PEAK * light
    img = Image.fromarray(np.round(value * 255).astype(np.uint8), "L")
    out = os.path.join(ROOT, "Public", "ground-fields-v1.webp")
    img.save(out, "WEBP", lossless=True, method=6)
    return out


def grain():
    size = 256
    rng = np.random.default_rng(20261223)
    # A speck is the sum of two uniform draws less one, as in the console: most are faint, a
    # few are strong. Positive specks are white, negative ones black.
    g = rng.random((size, size)) + rng.random((size, size)) - 1.0
    levels = 8
    strength = 0.13  # alpha of the strongest speck
    step = np.clip(np.round(np.abs(g) * levels), 0, levels).astype(np.uint8)
    # Palette: 0 is clear; 1..8 white at rising alpha; 9..16 black at rising alpha.
    index = np.where(step == 0, 0, np.where(g > 0, step, step + levels)).astype(np.uint8)
    palette, alpha = [0, 0, 0], [0]
    for k in range(1, levels + 1):
        palette += [255, 255, 255]
        alpha.append(int(round(255 * strength * k / levels)))
    for k in range(1, levels + 1):
        palette += [0, 0, 0]
        alpha.append(int(round(255 * strength * k / levels)))
    img = Image.fromarray(index, "P")
    img.putpalette(palette + [0, 0, 0] * (256 - len(palette) // 3))
    img.info["transparency"] = bytes(alpha)
    out = os.path.join(ROOT, "Public", "ground-grain-v1.png")
    img.save(out, optimize=True, transparency=bytes(alpha))
    return out


if __name__ == "__main__":
    for path in (fields(), grain()):
        print(os.path.relpath(path, ROOT), os.path.getsize(path), "bytes")
