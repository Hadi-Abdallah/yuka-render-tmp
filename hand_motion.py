# Finger path on the Dell touchpad, derived from the laptop recording's cursor track (tex/cursor-track.json,
# written by track_cursor.py). Pure numpy, so it can be checked without Blender:
#   python3 hand_motion.py          -> prints a summary and writes tex/finger-path.json
#
# Model of a person using a touchpad:
# * the cursor moves only while the index fingertip slides on the pad; pointer acceleration means fast
#   strokes cover more screen per cm: gain G(v) = 150 + 1.0*v px/cm (v = cursor speed in px/frame)
# * screen right -> pad right, screen down -> toward the user
# * the finger stays inside the touch area (0.7 cm from its border); when the next stroke would not fit,
#   the finger is lifted during the preceding pause and put down where the stroke fits
# * a click is a quick tap of the index: it lifts as the cursor stops, touches down once and the click
#   shows as it lifts again (the frame track_cursor.py reports). The thumb rests on the laptop edge.
# * long pauses: the fingertip floats a few mm above the pad and drifts, lands again before the next stroke
import json, math
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
PAD_HALF = np.array([5.8, 2.3])          # touch area half size in cm (the button strip below is separate)
MARGIN = 0.7
BOX = PAD_HALF-MARGIN

def gain(v):
    return 150.0+1.0*v

def ease(t):
    t = np.clip(t, 0, 1)
    return t*t*(3-2*t)

def plan(track_path=HERE/'tex/cursor-track.json', seed=7):
    d = json.load(open(track_path))
    W, H = d['size']
    n = len(d['track'])
    c = np.array([[t['x']*W, t['y']*H] for t in d['track']])
    rests = [tuple(r) for r in d['rests']]
    clicks = list(d['clicks'])
    rng = np.random.default_rng(seed)

    # finger displacement per frame (cm, pad axes: +x right, +y away from the user)
    dc = np.diff(c, axis=0, prepend=c[:1])
    v = np.linalg.norm(dc, axis=1)
    dp = np.stack([dc[:, 0], -dc[:, 1]], 1)/gain(v)[:, None]

    in_rest = np.zeros(n, bool)
    for a, b in rests:
        in_rest[a:b+1] = True
    # strokes: maximal runs of non-rest frames
    strokes = []
    i = 0
    while i < n:
        if in_rest[i]:
            i += 1; continue
        j = i
        while j+1 < n and not in_rest[j+1]:
            j += 1
        strokes.append((i, j)); i = j+1

    pos = np.zeros((n, 2)); lift = np.zeros(n)
    cur = np.array([0.6, -0.3])           # where the finger starts (rests there in the first pause)
    pos[:] = cur
    events = []
    def rest_containing(f):
        for a, b in rests:
            if a <= f <= b:
                return a, b
        return None

    for (a, b) in strokes:
        path = np.cumsum(dp[a:b+1], axis=0)
        ext = path.max(0)-path.min(0)
        scale = min(1.0, *(2*BOX/np.maximum(ext, 1e-6)))
        path *= scale
        lo = -BOX-path.min(0); hi = BOX-path.max(0)
        if np.all(cur >= lo) and np.all(cur <= hi):
            start = cur.copy()
        else:
            centre = (lo+hi)/2
            start = np.clip(cur+0.6*(centre-cur), lo, hi)
            events.append(('reposition', a, cur.copy(), start.copy()))
        pos[a:b+1] = start+path
        cur = pos[b].copy()
        # hold through the following rest (the rest frames are filled below)
        pos[b+1:] = cur
        if events and events[-1][0] == 'reposition' and events[-1][1] == a:
            events[-1] = ('reposition', a, events[-1][2], start)

    # fill rests: position = where the finger ended; then lay in repositions, taps and hovering
    # rebuild hold positions per rest
    for a, b in rests:
        prev = pos[a-1] if a > 0 else pos[0]
        pos[a:b+1] = prev
    # first rest: finger already on the pad where the first stroke starts
    first = strokes[0][0]
    pos[:first] = pos[first]

    for (_, a, frm, to) in [e for e in events if e[0] == 'reposition']:
        r = rest_containing(a-1)
        ra, rb = r if r else (max(0, a-8), a-1)
        t1 = a-1; t0 = max(ra+1, t1-8)
        L = max(1, t1-t0)
        for f in range(ra, a):
            s = ease((f-t0)/L)
            pos[f] = frm+(to-frm)*s
        for f in range(t0-1, t1+2):
            u = (f-(t0-1))/(L+2)
            lift[f] = max(lift[f], 0.55*math.sin(math.pi*np.clip(u, 0, 1)))

    # clicks: a tap of the index finger. The cursor stops because the finger lifts off; it comes down
    # once, quickly, and the click shows when it lifts again (the frame track_cursor.py reports).
    # (The thumb-on-button version needed the hand so far forward that the index went into the pad.)
    thumb = np.full(n, 0.45)
    tap_frames = []
    for ck in clicks:
        r = rest_containing(ck-1) or rest_containing(ck) or (ck-3, ck+3)
        ra, rb = r
        down = max(ra+1, ck-1)                 # fingertip on the pad
        up0 = max(ra, down-3)                  # lifts as the cursor stops
        peak = min(0.55, 0.22*(down-up0)+0.12)
        keys = [(up0, 0.0), ((up0+down)//2 if down-up0 > 1 else up0, peak), (down, 0.0), (down+2, 0.3), (down+6, 0.0)]
        for (f0, h0), (f1, h1) in zip(keys, keys[1:]):
            for f in range(max(0, f0), min(n, f1+1)):
                u = ease((f-f0)/max(1, f1-f0))
                lift[f] = max(lift[f], h0+(h1-h0)*u) if f != down else 0.0
        # back on the pad before the next stroke starts
        for f in range(rb-1, min(n, rb+2)):
            lift[f] = min(lift[f], 0.05)
        tap_frames.append(down)

    # long pauses: float the fingertip a little, land 4 frames before the next stroke
    for a, b in rests:
        if b-a < 30:
            continue
        busy = [k for k in tap_frames if a-6 <= k <= b+6]
        s0 = a+10
        s1 = b-4
        if busy:
            kk = max(busy)
            if kk+8 > s0: s0 = kk+8
        if s1-s0 < 14:
            continue
        hmax = 0.25+0.2*rng.random()
        for f in range(s0, s1+1):
            u = (f-s0)/(s1-s0)
            env = ease(u*4)*ease((1-u)*5)
            lift[f] = max(lift[f], hmax*env)
            pos[f] = pos[f]+env*np.array([0.12*math.sin(f*0.07+1), 0.08*math.sin(f*0.05)])

    return {'n': n, 'pos_cm': pos.round(4).tolist(), 'lift_cm': lift.round(4).tolist(), 'thumb_cm': thumb.round(4).tolist(), 'presses': [], 'taps': tap_frames,
            'strokes': strokes, 'reposition': [(int(e[1]), e[2].round(2).tolist(), e[3].round(2).tolist()) for e in events]}

if __name__ == '__main__':
    p = plan()
    P = np.array(p['pos_cm'])
    print('frames', p['n'], 'strokes', len(p['strokes']), 'taps', p['taps'])
    print('repositions', p['reposition'])
    print('x range', P[:, 0].min(), P[:, 0].max(), 'y range', P[:, 1].min(), P[:, 1].max())
    json.dump(p, open(HERE/'tex/finger-path.json', 'w'))
