# Moire on the screens, the way a phone camera makes it (used by post2.py when the EXR has the passes).
# The render's screen AOVs (filmed_look.py) say where each camera pixel lands on each panel. Here the
# panel's sub-pixel grid (R, G, B stripes with the black matrix around them) is sampled at the centres
# of the final 1080-wide pixels, as a sensor without an anti-aliasing filter does; the slow beats that
# survive the lens' own softness are the moire. It is only there where the panel is in focus (circle of
# confusion from the depth pass and the frame's lens / focus / f-number), and kept subtle.
import json, os
import numpy as np
import cv2

PANELS = {   # AOV: (pixels across, pixels down, stripe fill, strength)
    'scr_laptop': (1920, 1080, 0.78, 0.16),     # 15.6" FHD IPS
    'scr_phone': (1179, 2556, 0.70, 0.13),      # phone OLED
    'scr_tablet': (2160, 1620, 0.72, 0.13),     # iPad
}
SOFT = 1.1                 # px: lens + sensor softness on the sampled grid
_D = os.path.dirname(os.path.abspath(__file__))
_CAM = None

def read_layers(path):
    """screen UV passes + depth written next to a frame (filmed_look.py pass_outputs: <dir>/passes/
    <stem>_<pass>.exr), or None when the frame has none"""
    try:
        import OpenEXR, Imath
    except ImportError:
        return None
    d, stem = os.path.split(path); stem = os.path.splitext(stem)[0]
    FT = Imath.PixelType(Imath.PixelType.FLOAT)
    def load(name):
        q = os.path.join(d, 'passes', f'{stem}_{name}.exr')
        if not os.path.exists(q):
            return None
        f = OpenEXR.InputFile(q); dw = f.header()['dataWindow']
        W = dw.max.x-dw.min.x+1; H = dw.max.y-dw.min.y+1
        return np.stack([np.frombuffer(f.channel(c, FT), np.float32).reshape(H, W) for c in 'RGB'], -1)
    out = {}
    z = load('Depth')
    if z is not None:
        out['depth'] = z[..., 0]
    for a in PANELS:
        x = load(a)
        if x is not None:
            out[a] = x
    return out or None

def cam_params(frame):
    global _CAM
    if _CAM is None:
        p = os.path.join(_D, 'tex/camera-frames.json')
        _CAM = json.load(open(p)) if os.path.exists(p) else {}
    if not _CAM:
        return None
    r = _CAM['frames'].get(str(frame))
    return (r, _CAM['sensor_height_mm'], _CAM['unit_mm']) if r else None

def apply(im, layers, frame):
    """im: scene-linear, already at the final size. Returns im with moire on the in-focus screens."""
    H, W = im.shape[:2]
    cp = cam_params(frame)
    zs = layers.get('depth')
    if zs is not None:
        zs = cv2.resize(zs, (W, H), interpolation=cv2.INTER_AREA)
    for a, (nx, ny, fill, amp) in PANELS.items():
        if a not in layers:
            continue
        L = cv2.resize(layers[a], (W, H), interpolation=cv2.INTER_AREA)
        c = L[..., 2]
        inside = c > 0.985
        if inside.sum() < 200:
            continue
        u = np.where(inside, L[..., 0]/np.maximum(c, 1e-4), 0)
        v = np.where(inside, L[..., 1]/np.maximum(c, 1e-4), 0)
        sub = u*nx*3.0
        fx = sub-np.floor(sub); ix = np.mod(np.floor(sub), 3)
        fy = v*ny-np.floor(v*ny)
        lo = (1-fill)/2
        on = (fx > lo) & (fx < 1-lo) & (fy > 0.06) & (fy < 0.94)
        g = np.stack([(on & (ix == k)).astype(np.float32) for k in range(3)], -1)*(3.0/(fill*0.88))
        g = cv2.GaussianBlur(g, (0, 0), SOFT)          # the lens and sensor are not perfectly sharp
        mo = g-cv2.GaussianBlur(g, (0, 0), 14.0)        # beats only, around 0
        m = inside.astype(np.float32)
        m = cv2.erode(m, np.ones((5, 5), np.uint8))
        m = cv2.GaussianBlur(m, (0, 0), 3.0)
        if cp is not None and zs is not None:
            (lens, focus, fstop), sh_mm, unit = cp
            Z = np.maximum(zs*unit, 1.0); Dm = focus*unit
            coc_mm = (lens/fstop)*np.abs(Z-Dm)/Z*lens/max(Dm-lens, 1.0)
            coc_px = coc_mm*H/sh_mm
            m *= np.exp(-(coc_px/1.6)**2)
        im = im*(1+amp*mo*m[..., None])
    return np.clip(im, 0, None)
