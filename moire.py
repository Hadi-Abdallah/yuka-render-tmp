# Moire on the screens, the way a phone camera makes it (used by post2.py when the EXR has the passes).
# The render's screen AOVs (filmed_look.py) say where each camera pixel lands on each panel. Here the
# The render's screen AOVs (filmed_look.py) say where each final pixel lands on each panel. The panel's
# sub-pixel grid (R, G, B stripes, black matrix) is sampled the way the phone's sensor does it: Bayer sites
# at the sensor's own pitch (finer than the final pixels), then scaled down. Only beats slow enough to
# survive the scaling remain; that is the moire. Where they appear follows from the geometry. Only where
# the panel is in focus (circle of confusion from the depth pass and the frame's lens / focus / f-number).
import json, os
import numpy as np
import cv2

PANELS = {   # AOV: (pixels across, pixels down, stripe fill, strength)
    'scr_laptop': (1920, 1080, 0.78, 0.10),     # 15.6" FHD IPS
    'scr_phone': (1179, 2556, 0.70, 0.10),      # phone OLED
    'scr_tablet': (2160, 1620, 0.72, 0.14),     # iPad
}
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

SENSOR = 4032*0.857/1080  # photosites per final pixel: 12 MP read-out, minus the ~14% margin video stabilisation crops
SIGMA_S = 0.45           # lens + photosite blur, in sensor pixels
TERMS = ((1, 0), (0, 1), (1, 1), (1, -1), (2, 0))   # panel-grid harmonics that can beat with the sensor

def _beats(su, sv, fill, ch):
    """Low-frequency part of panel channel ch's sub-pixel grid, sampled by that channel's Bayer sites
    and scaled down to the final pixels. su, sv: panel pixel coordinates at each final pixel."""
    H, W = su.shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    pitch = 2.0/SENSOR if ch != 1 else 1.0/SENSOR        # R, B: every other site; G: (about) every site
    off = 0.0 if ch == 0 else (1.0/SENSOR if ch == 2 else 0.5/SENSOR)
    w = fill/3; cen = (ch+0.5)/3
    out = np.zeros((H, W))
    for ku, kv in TERMS:
        a = (2*np.sinc(ku*w) if ku else 1.0)*(2*np.sinc(kv*0.88) if kv else 1.0)
        phi = ku*(su-cen)+kv*sv                          # cycles
        gx = np.gradient(phi, axis=1); gy = np.gradient(phi, axis=0)    # cycles per final pixel
        mx = np.round(gx*pitch); my = np.round(gy*pitch)
        mx = cv2.medianBlur(mx.astype(np.float32), 5).astype(np.float64); my = cv2.medianBlur(my.astype(np.float32), 5).astype(np.float64)
        bx = gx-mx/pitch; by = gy-my/pitch               # what is left after aliasing, cycles per final px
        fs = np.hypot(gx, gy)/SENSOR                     # the grid's own frequency on the sensor
        mtf = np.exp(-2*np.pi**2*SIGMA_S**2*fs**2)
        keep = np.exp(-(np.hypot(bx, by)/0.22)**2)       # scaling down to 1080 keeps only slow beats
        out += a*mtf*keep*np.cos(2*np.pi*(phi-mx/pitch*(xx-off)-my/pitch*(yy-off)))
    return out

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
        L = cv2.resize(layers[a], (W, H), interpolation=cv2.INTER_LINEAR)
        c = L[..., 2]
        inside = c > 0.985
        if inside.sum() < 200:
            continue
        u = np.where(inside, L[..., 0]/np.maximum(c, 1e-4), np.nan)
        v = np.where(inside, L[..., 1]/np.maximum(c, 1e-4), np.nan)
        # fill outside the panel so gradients at its edge are sane
        for q in (u, v):
            msk = np.isnan(q); q[msk] = 0
        su, sv = u*nx, v*ny
        g = np.stack([_beats(su, sv, fill, k) for k in range(3)], -1).astype(np.float32)
        g = g/(2*np.sinc(fill/3)*np.exp(-2*np.pi**2*SIGMA_S**2))   # 1 = a full-strength beat; strength is amp
        m = inside.astype(np.float32)
        m = cv2.erode(m, np.ones((7, 7), np.uint8))
        m = cv2.GaussianBlur(m, (0, 0), 3.0)
        if cp is not None and zs is not None:
            (lens, focus, fstop), sh_mm, unit = cp
            Z = np.maximum(zs*unit, 1.0); Dm = focus*unit
            coc_mm = (lens/fstop)*np.abs(Z-Dm)/Z*lens/max(Dm-lens, 1.0)
            coc_px = coc_mm*H/sh_mm
            m *= np.exp(-(coc_px/1.6)**2)
        im = im*(1+amp*g*m[..., None])
    return np.clip(im, 0, None)
