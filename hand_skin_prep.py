# Skin detail from the owner's phone video, step 1 of 2 (plain python + OpenCV; step 2 is hand_skin.py).
#   python3 hand_skin_prep.py VIDEO OUTDIR FRAME[,FRAME...]
#   python3 hand_skin_prep.py --finish OUT.png       (after hand_skin.py)
# For each frame: a mask of the pixels that are the owner's skin (no laptop, desk, sleeve, blown-out
# highlights or edge pixels) and the skin's detail with the light taken out: the frame divided by a
# blurred copy of itself (blurred inside the mask only). What is left is hair, pores, creases, small
# veins, freckles and the local colour changes, around 1.0; the room's light is added back by the render.
# Writes OUTDIR/ratio-<f>.png (16 bit, value/2) and OUTDIR/mask-<f>.png.
import sys, os
import numpy as np
import cv2

if sys.argv[1] == '--finish':
    # hand_skin.py's baked arrays -> PNGs (flip: Blender stores the bottom row first)
    png = sys.argv[2]
    d = np.load(png.replace('.png', '.npy'))[::-1]
    w = np.load(png.replace('.png', '-weight.npy'))[::-1]
    cv2.imwrite(png, (np.clip(d/2, 0, 1)[..., ::-1]*65535).astype(np.uint16))
    cv2.imwrite(png.replace('.png', '-weight.png'), (np.clip(w/2, 0, 1)*255).astype(np.uint8))
    sys.exit()
video, outdir, frames = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(',')]
os.makedirs(outdir, exist_ok=True)
FINE = 16.0      # px: detail finer than ~4 mm on the hand at the filming distance is kept whole
MID = 60.0       # px: detail between FINE and MID (knuckle colour, veins) is kept at MID_GAIN
MID_GAIN = 0.45

def blur_masked(img, m, sigma):
    k = int(sigma*3)*2+1
    num = cv2.GaussianBlur(img*m[..., None], (k, k), sigma)
    den = cv2.GaussianBlur(m, (k, k), sigma)
    return num/np.maximum(den, 1e-4)[..., None]

cap = cv2.VideoCapture(video)
for f in frames:
    cap.set(cv2.CAP_PROP_POS_FRAMES, f)
    ok, im = cap.read()
    if not ok:
        print('no frame', f); continue
    img = im[..., ::-1].astype(np.float32)/255.0                # RGB
    lin = np.where(img <= 0.04045, img/12.92, ((img+0.055)/1.055)**2.4)
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s, v = hsv[..., 0]*2, hsv[..., 1]/255, hsv[..., 2]/255
    grey = (s < 0.09) & (v < 0.72)                # laptop, trackpad, sleeve
    desk = (s > 0.58)                             # the orange desk in the warm light
    dark = v < 0.28
    blown = img.max(2) > 0.985
    hue_ok = (h < 50) | (h > 330) | (s < 0.12)
    m = (~grey) & (~desk) & (~dark) & hue_ok
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m = cv2.erode(m, np.ones((9, 9), np.uint8))   # off the edges, where skin and background mix
    m = m.astype(np.float32)*(~cv2.dilate(blown.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool))
    b1 = blur_masked(lin, m, FINE)
    b2 = blur_masked(lin, m, MID)
    fine = lin/np.maximum(b1, 1e-4)
    mid = b1/np.maximum(b2, 1e-4)
    ratio = fine*mid**MID_GAIN
    ratio = np.clip(ratio, 0.0, 1.99)*m[..., None]+(1-m[..., None])
    cv2.imwrite(f'{outdir}/ratio-{f}.png', (ratio[..., ::-1]/2*65535).astype(np.uint16))
    cv2.imwrite(f'{outdir}/mask-{f}.png', (m*255).astype(np.uint8))
    print('prep', f, 'skin px', int(m.sum()))
