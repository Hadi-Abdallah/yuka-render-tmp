# Generates tex/pedia-handwriting.png: ballpoint homework on the open Pedia spread.
# python3 pedia_handwriting.py   (Pillow + numpy; seeded, deterministic)
# The image covers the whole open spread (UV of 'Open Pedia pages with French school ruling'):
# 330 x 215 mm, x = u, y = 1 - v. Seyes heavy lines sit every 8 mm from the bottom edge.
import math, random
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PX = 12                       # pixels per mm
W, H = 330 * PX, 215 * PX
FONT = Path(__file__).with_name('fonts') / 'PlaywriteFRTrad.ttf'
rng = random.Random(1208)

def font(size_px, weight):
    f = ImageFont.truetype(str(FONT), size_px)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f

# Size the font so the x-height is ~2.3 mm (just over one 2 mm guide), as a pupil writes on Seyes.
probe = font(200, 300)
xh = probe.getbbox('x', anchor='ls')
size = round(200 * 2.3 * PX / (xh[3] - xh[1]))
size = max(size, 10)

ink_layer = np.zeros((H, W), np.float32)    # blue ballpoint coverage
red_layer = np.zeros((H, W), np.float32)    # red ruler underlines

def heavy_line_y(k):
    """Image row of Seyes heavy line k (k*8 mm above the bottom edge of the spread)."""
    return H - k * 8 * PX

def draw_word(layer, text, x, y, slope, pressure):
    f = font(round(size * rng.uniform(.975, 1.03)), rng.uniform(280, 360))
    box = f.getbbox(text, anchor='ls')
    pad = 6 * PX
    w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
    img = Image.new('L', (w, h), 0)
    ImageDraw.Draw(img).text((pad - box[0], pad - box[1]), text, font=f, fill=255, anchor='ls')
    img = img.rotate(math.degrees(slope) + rng.uniform(-1.2, 1.2), resample=Image.BICUBIC,
                     center=(pad - box[0], pad - box[1]))
    a = np.asarray(img, np.float32) / 255 * pressure
    ox, oy = int(x - (pad - box[0])), int(y - (pad - box[1]) + rng.uniform(-.25, .25) * PX)
    y0, x0 = max(oy, 0), max(ox, 0)
    y1, x1 = min(oy + h, H), min(ox + w, W)
    if y1 > y0 and x1 > x0:
        sub = a[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        layer[y0:y1, x0:x1] = np.maximum(layer[y0:y1, x0:x1], sub)
    return x + (box[2] - box[0])

def write_line(page, k, text, indent=0.0, strike=None):
    """Write one line on page 0 (left) or 1 (right), baseline on heavy line k."""
    page_left = page * 165 * PX
    x = page_left + (24.5 + indent + rng.uniform(-.6, .6)) * PX
    base = heavy_line_y(k) + rng.uniform(-.2, .35) * PX
    slope = rng.uniform(-.006, .004)            # lines drift a little
    pressure = rng.uniform(.80, .93)
    space = f_space = font(size, 320).getlength(' ') * rng.uniform(.9, 1.15)
    spans = []
    for i, word in enumerate(text.split(' ')):
        start = x
        y = base - (x - page_left) * math.tan(slope) * .25
        x = draw_word(ink_layer, word, x, y, slope, pressure * rng.uniform(.94, 1.04))
        spans.append((start, x, y))
        x += space * rng.uniform(.85, 1.2)
    if strike is not None:                       # a pupil crossing out a wrong answer
        a, b = strike
        x0, x1, y = spans[a][0], spans[b][1], spans[a][2] - 1.25 * PX
        pen_stroke(ink_layer, [(x0 - 3, y + 4), (x1 + 4, y - 6)], .21 * PX, pressure)
        pen_stroke(ink_layer, [(x0, y - 8), (x1 + 2, y + 1)], .19 * PX, pressure * .9)
    return spans

def pen_stroke(layer, pts, radius, pressure):
    img = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(img)
    d.line(pts, fill=255, width=max(1, round(2 * radius)), joint='curve')
    a = np.asarray(img, np.float32) / 255 * pressure
    np.maximum(layer, a, out=layer)

def ruler_underline(spans, color_layer=None):
    """Straight ruler line under a title, slightly longer than the words."""
    layer = red_layer if color_layer is None else color_layer
    x0, x1 = spans[0][0] - .8 * PX, spans[-1][1] + 1.5 * PX
    y = spans[0][2] + 1.3 * PX + rng.uniform(-.2, .2) * PX
    pen_stroke(layer, [(x0, y), (x1, y + rng.uniform(-.6, .6) * PX)], .22 * PX, .88)

# ---- Left page: full -------------------------------------------------------------
L = 0
write_line(L, 24, 'Mardi 8 décembre', indent=58)
ruler_underline(write_line(L, 23, 'Exercice 12 p. 87'))
write_line(L, 22, 'a) 3,5 × 4 = 14')
write_line(L, 21, 'b) 12,6 ÷ 3 = 4,2')
write_line(L, 20, 'c) (7 + 5) × 2 = 24')
ruler_underline(write_line(L, 18, 'Problème'))
write_line(L, 17, 'Léa achète 3 cahiers à 2,40 € et')
write_line(L, 16, 'un stylo à 1,85 €. Combien paie-t-elle ?')
write_line(L, 15, '3 × 2,40 = 7,20', indent=4)
write_line(L, 14, '7,20 + 1,85 = 9,05', indent=4)
s = write_line(L, 13, 'Elle paie 9,05 €.')
ruler_underline(s)
ruler_underline(write_line(L, 11, 'Exercice 13 p. 87'))
write_line(L, 10, 'a) 0,25 × 100 = 25')
write_line(L, 9, 'b) 48 ÷ 0,5 = 24  48 ÷ 0,5 = 96', strike=(1, 5))
write_line(L, 8, 'c) 1,2 + 3,45 = 4,65')
write_line(L, 7, 'd) 9 − 4,35 = 4,65')
write_line(L, 6, 'e) 15 × 0,1 = 1,5')

# ---- Right page: work in progress, stops mid-exercise -----------------------------
R = 1
ruler_underline(write_line(R, 24, 'Exercice 14 p. 88'))
write_line(R, 23, "Calculer l'aire du rectangle :")
write_line(R, 22, 'L = 6 cm   l = 3,5 cm', indent=4)
write_line(R, 21, 'A = L × l', indent=4)
write_line(R, 20, 'A = 6 × 3,5', indent=4)
write_line(R, 19, 'A = 21', indent=4)

# ---- Ballpoint texture: uneven ink laydown, slightly soft edges, small blobs -------
noise = np.asarray(Image.effect_noise((W // 6, H // 6), 64).resize((W, H), Image.BICUBIC),
                   np.float32) / 255
fine = np.random.default_rng(8).random((H, W), dtype=np.float32)

def finish(layer, blur):
    a = np.asarray(Image.fromarray((layer * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(blur)), np.float32) / 255
    a *= .90 + .22 * noise                    # ballpoint density varies along strokes
    a *= np.where(fine < .035, .55, 1.0)      # skipped ink specks
    return np.clip(a, 0, 1)

ink = finish(ink_layer, .55)
red = finish(red_layer, .45)

# RGBA: ink colours on transparent paper. Blue ballpoint, red felt-free ruler pen.
blue = np.array([18, 40, 150], np.float32)   # Bic-type blue paste
redc = np.array([168, 30, 38], np.float32)
alpha = np.maximum(ink, red)
rgb = (blue * ink[..., None] + redc * red[..., None]) / np.maximum(ink + red, 1e-4)[..., None]
out = np.dstack([rgb, alpha * 255]).clip(0, 255).astype(np.uint8)
Path('tex').mkdir(exist_ok=True)
Image.fromarray(out, 'RGBA').save('tex/pedia-handwriting.png', optimize=True)
print('wrote tex/pedia-handwriting.png', out.shape, 'font size', size)
