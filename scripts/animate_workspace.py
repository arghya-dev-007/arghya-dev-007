"""Render the original 1024x576 workspace using Pillow and NumPy."""
from pathlib import Path
import math

import numpy as np
from PIL import Image, ImageDraw

assets = Path(__file__).resolve().parents[1] / "assets"
source = Image.open(assets / "pixel-workspace-source.png").convert("RGB")
assert source.size == (1024, 576)
base = np.asarray(source, dtype=np.float32)
y, x = np.ogrid[:576, :1024]


def spot(cx, cy, rx, ry):
    return np.maximum(0, 1 - ((x - cx) / rx)**2 - ((y - cy) / ry)**2)**2


def region(*vertices):
    mask = Image.new("L", source.size)
    ImageDraw.Draw(mask).polygon(vertices, fill=1)
    return np.asarray(mask, dtype=np.float32)


screen = region((506, 215), (726, 210), (727, 345), (506, 337))
lamp = region((769, 203), (839, 214), (844, 223), (812, 222), (778, 214))
keyboard = region((539, 391), (655, 403), (656, 419), (616, 438), (544, 430))
desk = region((546, 431), (660, 392), (851, 429), (842, 478), (540, 449))
mouse = region((688, 433), (699, 420), (719, 416), (741, 431), (738, 443), (688, 444))
# Preserve occlusion along the developer's hand and sleeve.
lit = region((492, 166), (930, 130), (932, 482), (533, 457),
             (545, 403), (537, 380), (501, 337), (495, 282))
red, green, blue = base.transpose(2, 0, 1)
reflectivity = np.clip((blue - red) / 110, 0, 1)
warm = (spot(812, 221, 117, 130) * (.25 + np.minimum(red / 120, 1))
        + lamp * .85 + spot(840, 457, 108, 26) * desk * .42)
cool = (spot(611, 284, 175, 144) * .38
        + screen * (.33 + .57 * reflectivity)
        + keyboard * (.29 + 1.18 * reflectivity)
        + mouse * (.42 + .95 * reflectivity)
        + desk * (spot(596, 446, 137, 27) + spot(759, 457, 94, 34)) * (.43 + reflectivity)
        + spot(795, 355, 70, 105) * reflectivity * .48
        + spot(711, 391, 42, 42) * .24)
amber = (lit * warm)[..., None] * np.array([21, 13, 4], np.float32)
azure = (lit * cool)[..., None] * np.array([2, 9, 18], np.float32)


def frame(t):
    # Whole harmonics close the loop without duplicating the first frame.
    flicker = .27 + .31 * math.sin(2*t) + .15 * math.sin(5*t + .4) + .07 * math.sin(9*t)
    glow = .29 + .51 * math.sin(t - .8) + .15 * math.sin(3*t + .1)
    rgb = np.clip(base + amber * flicker + azure * glow, 0, 255)
    return Image.fromarray(rgb.astype(np.uint8))


# Use one palette across all frames to avoid shimmer on stationary pixels.
samples = Image.new("RGB", (1024, 576 + 4 * 340))
samples.paste(source)
for i in range(4):
    samples.paste(frame(i * math.pi / 2).crop((490, 150, 930, 490)), (0, 576 + i*340))
    samples.paste(frame((i+.5) * math.pi / 2).crop((490, 150, 930, 490)), (440, 576 + i*340))
# Give rare highlights (neon, foliage, skin) enough weight in the palette.
pixels = np.asarray(samples).reshape(-1, 3)
_, index = np.unique(pixels // 8, axis=0, return_index=True)
swatches = np.concatenate([pixels[::60], pixels[index], pixels[index]])
palette = Image.fromarray(swatches[None, :, :]).quantize(colors=255, kmeans=2)
frames = [frame((i + 55) * math.tau / 60).quantize(palette=palette, dither=Image.Dither.NONE)
          for i in range(60)]
frames[0].save(assets / "pixel-workspace.gif", save_all=True, append_images=frames[1:],
               duration=100, loop=0, disposal=1, optimize=True)
