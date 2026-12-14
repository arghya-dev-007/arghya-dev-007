"""Render the original 1024x576 workspace using Pillow, NumPy and SciPy."""
from pathlib import Path

from math import cos, sin, tau, pi
import numpy as np
from scipy.ndimage import binary_closing, binary_dilation, distance_transform_edt
from PIL import Image, ImageDraw

FRAMES = 96
# GIF timing is in centiseconds. Three frames every 250 ms averages 12 fps.
DELAYS = [80, 90, 80] * (FRAMES // 3)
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
amber = (lit * warm)[..., None] * np.array([46, 28, 8], np.float32)
azure = (lit * cool)[..., None] * np.array([3, 13, 26], np.float32)

# Keep rain behind the blinds, plant, figurine and chair.
glass = region((72, 93), (359, 124), (359, 211), (349, 251),
               (356, 279), (325, 284), (310, 324), (255, 325),
               (255, 340), (184, 342), (182, 291), (123, 291),
               (123, 229), (72, 222))
glass += region((32, 87), (52, 90), (52, 222), (32, 219))
# Keep the neon lettering unobstructed.
glass[171:251, 220:248] = 0
rng = np.random.default_rng(127)
drops = [(rng.integers(34, 405), rng.random(), rng.integers(3, 6),
          rng.integers(6, 17), rng.integers(50, 116)) for _ in range(105)]
# Small beads cling to the glass, then speed up, leaving a fading trail.
beads = [(91, 112, 84, .03), (136, 152, 108, .62), (182, 126, 82, .33),
         (202, 218, 113, .87), (255, 141, 104, .46), (280, 207, 95, .17),
         (326, 134, 118, .73), (345, 171, 84, .94)]


def rain(t):
    # Each streak makes a whole number of passes, wrapping outside the glass.
    layer = Image.new("L", source.size)
    draw = ImageDraw.Draw(layer)
    for left, phase, cycles, length, strength in drops:
        progress = (phase + cycles * t / tau) % 1
        top = int(65 + 295 * progress)
        column = int(left - 47 * progress)
        draw.line((column, top, column - 2, top + length), fill=int(strength))
        draw.line((column, top, column - 1, top + length // 2), fill=int(strength // 3))
    for left, start, distance, phase in beads:
        age = (phase + t/tau) % 1
        progress = age - .75*sin(4*pi*age)/(4*pi)
        column = left + round(1.6*sin(t + tau*phase))
        row = start + round(distance * progress)
        strength = round(174 * sin(pi*age)**2)
        draw.line((column, row-11, column, row-2), fill=strength//4)
        draw.rectangle((column, row-2, column+1, row), fill=strength//2)
        draw.point((column, row), fill=strength)
    return (glass * np.asarray(layer))[..., None] * np.array([.36, .76, 1], np.float32)


# Cut original sprites once. Only the few pixels exposed at a moving
# silhouette use the nearest unobscured background colour.
class Sprite:
    def __init__(self, vertices, pivot, margin=8, isolate=None):
        mask = region(*vertices).astype(bool)
        if isolate is not None:
            # Join small colour gaps inside a leaf and keep its dark outline.
            mask &= binary_dilation(binary_closing(isolate, iterations=2), iterations=1)
        rows, cols = np.where(mask)
        self.left = max(0, cols.min() - margin)
        self.top = max(0, rows.min() - margin)
        self.box = np.s_[self.top:rows.max()+margin, self.left:cols.max()+margin]
        self.mask = mask[self.box]
        self.pivot = (pivot[0] - self.left, pivot[1] - self.top)
        self.sprite = source.crop((self.left, self.top,
                                   self.left + self.mask.shape[1],
                                   self.top + self.mask.shape[0])).convert("RGBA")
        self.sprite.putalpha(Image.fromarray(self.mask.astype(np.uint8) * 255))
        self.background = tuple(distance_transform_edt(
            self.mask, return_distances=False, return_indices=True))

    def move(self, rgb, angle=0, dx=0, dy=0):
        patch = rgb[self.box]
        transformed = np.asarray(self.sprite.rotate(
            angle, center=self.pivot, translate=(dx, dy), resample=Image.Resampling.NEAREST))
        visible = transformed[..., 3] > 0
        uncovered = self.mask & ~visible
        patch[uncovered] = patch[self.background][uncovered]
        patch[visible] = transformed[visible, :3]


head = Sprite([(355,248),(362,241),(368,227),(359,219),(371,220),(389,206),
               (394,206),(399,193),(410,189),(429,191),(446,202),(471,213),
               (494,231),(482,232),(495,245),(485,243),(484,269),(473,287),
               (462,301),(455,312),(434,303),(427,306),(411,299),(367,288)],
              (425,298))
figure = Sprite([(126,324),(130,308),(132,295),(143,301),(164,301),
                 (174,294),(180,313),(181,330),(170,339),(139,340),(127,333)],
                (154,340))
ear = Sprite([(127,482),(135,462),(153,476),(147,487)], (137,481))
vine = Sprite([(851,75),(923,78),(920,153),(904,193),(873,180),(851,128)],
              (886,78), isolate=(green > red * .92) & (green > blue * .75))
leaves = Sprite([(2,311),(12,286),(43,277),(6,266),(28,252),(28,226),
                 (62,240),(88,231),(117,247),(83,267),(115,273),(126,300),
                 (112,297),(116,320),(74,319),(18,320)], (59,321), isolate=(green > red * 1.25) &
                (blue < 1.7 * green) & (green > 10))
desk_plant = Sprite([(926,328),(926,290),(944,286),(937,265),(958,263),
                     (974,254),(990,266),(1012,273),(1002,299),(1018,329),
                     (985,331),(952,331)], (970,332),
                    isolate=(green > red * 1.14) & (green > blue * .83))


# A breathing cycle lifts only the curled flank, anchored at the bedding.
chest_y, chest_x = np.mgrid[452:519, 37:132]
chest_lift = np.clip(1 - ((chest_x - 87) / 47)**2, 0, 1)
chest_lift *= np.clip((519 - chest_y) / 45, 0, 1) * np.clip((chest_y - 452) / 10, 0, 1)


def characters(rgb, t):
    beat = .5 - .5 * cos(5*t + .2*sin(2*t))
    head.move(rgb, -2.15 * beat, dy=round(2 * beat))
    figure.move(rgb, 3.2*sin(2*t), dx=round(sin(2*t)))
    lift = np.rint(chest_lift * (2 - 2*cos(2*t))).astype(int)
    rgb[452:519, 37:132] = base[chest_y + lift, chest_x]
    ear.move(rgb, 10 * max(0, cos(t - 4.3))**135)
    vine.move(rgb, 1.7*sin(t) + .55*sin(3*t))
    leaves.move(rgb, 1.8*sin(t + 1.4) + .5*sin(2*t))
    desk_plant.move(rgb, 1.35*sin(t - .55) + .4*sin(3*t + .1))


# Retain the original editor tabs, file tree, borders and status bars.
panes = [(542, 224, 655, 327), (662, 223, 724, 270), (662, 295, 724, 332)]
fan_y, fan_x = np.mgrid[-26:27, -16:17]
radius = np.hypot(fan_x / 14, fan_y / 24)
azimuth = np.arctan2(fan_y / 24, fan_x / 14)
key_light = keyboard[390:440, 535:660] * reflectivity[390:440, 535:660]
mouse_strip = mouse[415:445, 688:742] * reflectivity[415:445, 688:742]


def electronics(rgb, t, glow):
    for left, top, right, bottom in panes:
        panel = rgb[top:bottom, left:right]
        panel[:] = np.roll(panel, -round((bottom-top) * t / tau), axis=0)
    if cos(8*t) > 0:
        rgb[322:324, 571:578] = (98, 239, 255)
    for cx, cy, phase, gain in [(770, 309, 0, .56), (809, 311, 1.4, 1)]:
        # Seven swept impeller blades viewed obliquely through the glass.
        sweep = azimuth - radius*.85 - 2*t + phase
        blades = np.clip(.34 + .66*np.cos(7*sweep), 0, 1)
        rotor = blades * (radius > .28) * (radius < .9)
        ring = np.exp(-((radius - .98)/.09)**2)
        light = gain * (.78 + .22*sin(3*t + phase)) * (rotor + .68 * ring)
        light[:, cx + fan_x[0] > 816] = 0
        rgb[cy-26:cy+27, cx-16:cx+17] += light[..., None] * (7, 115, 149)
    if round(t * FRAMES / tau) in {4, 5, 9, 28, 29, 55, 59, 60, 82, 83}:
        rgb[268:270, 844:848] = (122, 240, 255)
    wave = (.5 + .5*np.cos(np.arange(125)*.049 - 3*t))**2
    rgb[390:440, 535:660] += (key_light * wave * (.78 + .22*glow))[..., None] * (45, 140, 91)
    pulse = .36 + .28*sin(3*t - 1) + .32*glow
    rgb[415:445, 688:742] += (mouse_strip * pulse)[..., None] * (55, 132, 98)


# Pixel coordinates of existing city windows, and stars confined to the sky.
windows = [(83,183),(95,191),(106,207),(152,215),(164,215),(191,201),
           (191,227),(210,280),(221,281),(266,217),(274,217),(291,251),
           (302,252),(268,274),(306,275),(313,169),(336,169),(115,268)]
stars = [(598,49),(617,78),(642,37),(654,70),(706,75),(713,42),(629,61),(602,90)]
dust = [(rng.random(), rng.random(), rng.random()) for _ in range(26)]
splashes = [(rng.integers(187, 251), rng.random()) for _ in range(8)]
window_timing = [(rng.random()*tau, rng.integers(1, 4)) for _ in windows]
neon = spot(233,209,48,72)
symbol = region((455,139),(518,138),(517,164),(455,166)) * np.clip(green/69, 0, 1)


def city(rgb, t):
    dip = max(0, cos(2*t - 1.45))**44 + .45*max(0, cos(2*t - 1.87))**120
    rgb += (neon * (.25 + .12*sin(3*t) - .33*dip))[..., None] * (99, 28, 109)
    rgb[170:251, 220:247] *= 1 - .10*dip
    for i, (left, top) in enumerate(windows):
        phase, speed = window_timing[i]
        level = np.clip(2.8*sin(speed*t + phase) - 1.5, 0, 1)
        rgb[top:top+5, left:left+3] += level * np.array([39, 72, 82])
    rgb += (symbol * (.5 - .5*cos(2*t)))[..., None] * (9, 117, 140)
    for i, (cx, cy) in enumerate(stars):
        intensity = max(0, sin((2 + i%3)*t + 2.2*i))**4
        rgb[cy-1:cy+2, cx] += intensity * np.array([75, 110, 158])
        rgb[cy, cx-1:cx+2] += intensity * np.array([75, 110, 158])
    for cx, phase in splashes:
        age = (phase + 3*t/tau) % 1
        if age < .18:
            for side in (-1, 1):
                col = cx + side*round(age * 24)
                row = 346 - round(4*sin(pi*age/.18))
                rgb[row:row+2, col:col+2] += (1-age/.18)*np.array([69, 145, 185])


def atmosphere(rgb, t):
    for u, v, phase in dust:
        age = (v + t/tau) % 1
        row = round(341 - age*120)
        col = round(808 + (u-.5)*(121-60*age) + 5*sin(t + tau*phase))
        rgb[row:row+2, col:col+2] += sin(pi*age)**2 * np.array([113, 76, 33])

    # Steam starts at the rim and trails off towards the lamp.
    for strand in range(2):
        for h in range(117):
            a = h / 117
            curl = sin(11*a - 2*t + strand*2.9)
            col = round(698 + 12*strand + 56*a*a + (3+8*a)*curl)
            glow = (1-a)**1.6 * (.47 + .35*sin(15*a - 3*t + strand*3))
            rgb[363-h, col:col+2] += glow * np.array([126, 112, 102])


def frame(t):
    t %= tau
    flicker = .21 + .32*sin(3*t) + .11*sin(5*t + .4) + .05*sin(9*t)
    glow = .25 + .48*sin(2*t - .8) + .1*sin(3*t + .1)
    rgb = base + amber*flicker + azure*glow
    city(rgb, t)
    rgb += rain(t)
    characters(rgb, t)
    electronics(rgb, t, glow)
    atmosphere(rgb, t)
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))


def render():
    # A global palette prevents colour shimmer on the stationary background.
    samples = np.concatenate([np.asarray(frame(i*tau/6))[::3, ::3].reshape(-1, 3)
                              for i in range(6)])
    _, index = np.unique(samples // 8, axis=0, return_index=True)
    swatches = np.concatenate([samples[::12], samples[index], samples[index]])
    palette = Image.fromarray(swatches[None, :, :]).quantize(colors=255, kmeans=2)
    full_color = [frame(i*tau/FRAMES) for i in range(FRAMES)]
    frames = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in full_color]
    frames[0].save(assets / "pixel-workspace-animated.gif", save_all=True,
                   append_images=frames[1:], duration=DELAYS, loop=0, disposal=1, optimize=True)
    # Retain the original RGB pixels in the optional true-colour version.
    full_color[0].save(assets / "pixel-workspace-animated.webp", save_all=True,
                       append_images=full_color[1:], duration=DELAYS, loop=0,
                       lossless=True, quality=70, method=3)


if __name__ == "__main__":
    render()
