# The phone's lock screen for the notification near the end of the take (filmed_look.py).
#   python3 lockscreen.py            -> tex/lockscreen.png (wallpaper, clock, date, status bar)
#                                       tex/lockscreen-card.png (the notification card alone, RGBA)
# Same aspect as phone.mp4 (800x1732), drawn at 1.5x. Arabic: Noto Sans Arabic; clock: Inter Display
# (both OFL, fonts/). The app icon is the Yuka logo taken from the owner's own phone recording.
import math, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

D = os.path.dirname(os.path.abspath(__file__))
W, H = 1200, 2598
assert features.check('raqm'), 'Arabic text needs Pillow with libraqm'
AR = lambda s: ImageFont.truetype(f'{D}/fonts/NotoSansArabic-{"Bold" if s[1] else "Regular"}.ttf', s[0], layout_engine=ImageFont.Layout.RAQM)
CLOCK = ImageFont.truetype(f'{D}/fonts/InterDisplay-SemiBold.otf', 330)
LAT = ImageFont.truetype(f'{D}/fonts/InterDisplay-Medium.otf', 44)
TIME, DATE = '10:52', 'الجمعة، 11 ديسمبر'
APP, TITLE, BODY, WHEN = 'يُوكا', 'خلطتك جاهزة', 'تارو مع كريمة وصوص فراولة. تعال استلمها 🙂'.replace(' 🙂', ''), 'الآن'

rng = np.random.default_rng(7)

def wallpaper():
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    top = np.array([24, 20, 58], np.float32); bot = np.array([8, 8, 22], np.float32)
    t = (y/H)[..., None]
    img = top*(1-t)+bot*t
    def blob(cx, cy, r, col, a):
        d = np.exp(-(((x-cx)/r)**2+((y-cy)/(r*1.25))**2))[..., None]
        return d*np.array(col, np.float32)*a
    img += blob(250, 1900, 520, (120, 60, 190), 0.55)+blob(980, 700, 600, (40, 70, 190), 0.45)+blob(700, 2400, 420, (170, 70, 150), 0.30)
    img += rng.normal(0, 1.2, img.shape)          # no banding
    return np.clip(img, 0, 255)

def text_center(dr, cx, y, s, font, fill):
    w = dr.textlength(s, font=font)
    dr.text((cx-w/2, y), s, font=font, fill=fill)

def status_bar(dr):
    # dynamic island (black pill, as in the owner's recording) and signal / wifi / battery at the right
    dr.rounded_rectangle((W/2-190, 34, W/2+190, 134), radius=50, fill=(0, 0, 0))
    x0, yb = 905, 100
    for i, h in enumerate((14, 21, 28, 35)):
        dr.rounded_rectangle((x0+i*16, yb-h, x0+i*16+10, yb), radius=3, fill=(255, 255, 255))
    cx, cy = 1012, 104
    for r, w_ in ((38, 7), (25, 7)):
        dr.arc((cx-r, cy-r, cx+r, cy+r), 225, 315, fill=(255, 255, 255), width=w_)
    dr.ellipse((cx-6, cy-14, cx+6, cy-2), fill=(255, 255, 255))
    dr.rounded_rectangle((1058, 70, 1126, 104), radius=10, outline=(255, 255, 255, 150), width=4)
    dr.rounded_rectangle((1064, 76, 1108, 98), radius=6, fill=(255, 255, 255))
    dr.rounded_rectangle((1129, 80, 1135, 94), radius=2, fill=(255, 255, 255, 150))

def corner_buttons(dr):
    for cx in (170, W-170):
        dr.ellipse((cx-78, 2330-78, cx+78, 2330+78), fill=(255, 255, 255, 46))
    # torch (left) and camera (right)
    cx, cy = 170, 2330
    dr.rounded_rectangle((cx-15, cy-10, cx+15, cy+42), radius=6, fill=(255, 255, 255))
    dr.polygon([(cx-26, cy-38), (cx+26, cy-38), (cx+16, cy-10), (cx-16, cy-10)], fill=(255, 255, 255))
    cx = W-170
    dr.rounded_rectangle((cx-36, cy-24, cx+36, cy+28), radius=10, fill=(255, 255, 255))
    dr.rounded_rectangle((cx-14, cy-33, cx+14, cy-20), radius=4, fill=(255, 255, 255))
    dr.ellipse((cx-14, cy-12, cx+14, cy+16), fill=(30, 28, 60))
    dr.rounded_rectangle((W/2-140, 2556, W/2+140, 2568), radius=6, fill=(255, 255, 255, 230))

def app_icon(size):
    src = Image.open(f'{D}/tex/yuka-logo.png').convert('RGBA')
    ic = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    m = Image.new('L', (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size-1, size-1), radius=int(size*0.23), fill=255)
    bg = Image.new('RGBA', (size, size), (250, 248, 252, 255))
    lg = src.copy(); lg.thumbnail((int(size*0.80), int(size*0.80)), Image.LANCZOS)
    bg.alpha_composite(lg, ((size-lg.width)//2, (size-lg.height)//2+2))
    ic.paste(bg, (0, 0), m)
    return ic

base = wallpaper()
img = Image.fromarray(base.astype(np.uint8)).convert('RGBA')
ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); dr = ImageDraw.Draw(ov)
status_bar(dr)
text_center(dr, W/2, 236, DATE, AR((54, True)), (255, 255, 255, 225))
text_center(dr, W/2, 300, TIME, CLOCK, (255, 255, 255, 240))
corner_buttons(dr)
img.alpha_composite(ov)
img.convert('RGB').save(f'{D}/tex/lockscreen.png')

# notification card: frosted (the wallpaper under it, blurred and lightened), rounded, right-to-left
x0, y0, x1, y1 = 44, 1560, W-44, 1800
frost = Image.fromarray(base.astype(np.uint8)).filter(ImageFilter.GaussianBlur(60))
fr = np.array(frost, np.float32)
fr = fr*0.32+np.array([214, 210, 224], np.float32)*0.68
card = Image.new('RGBA', (W, H), (0, 0, 0, 0))
m = Image.new('L', (W, H), 0)
ImageDraw.Draw(m).rounded_rectangle((x0, y0, x1, y1), radius=56, fill=255)
card.paste(Image.fromarray(np.clip(fr, 0, 255).astype(np.uint8)).convert('RGBA'), (0, 0), m)
cd = ImageDraw.Draw(card)
ic = app_icon(104)
card.alpha_composite(ic, (x1-38-104, y0+42))
tx = x1-38-104-30                                # right edge of the text (RTL)
f_app, f_title, f_body, f_when = AR((40, True)), AR((44, True)), AR((42, False)), AR((36, False))
def rtext(y, s, f, fill):
    w = cd.textlength(s, font=f); cd.text((tx-w, y), s, font=f, fill=fill)
rtext(y0+30, TITLE, f_title, (18, 16, 26, 255))
rtext(y0+96, BODY, f_body, (30, 28, 40, 235))
cd.text((x0+40, y0+38), WHEN, font=f_when, fill=(50, 48, 64, 170))
# a thin app label is not shown on iOS-style stacked cards; the icon says which app it is
card.save(f'{D}/tex/lockscreen-card.png')
prev = img.copy(); prev.alpha_composite(card); prev.convert('RGB').resize((W//2, H//2), Image.LANCZOS).save(f'{D}/tex/lockscreen-preview.jpg', quality=90)
print('lockscreen written')
