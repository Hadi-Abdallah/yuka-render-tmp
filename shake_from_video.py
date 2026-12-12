# Real handheld camera shake, measured from the owner's own phone video.
#   python3 shake_from_video.py VIDEO TRACK.json OUT.json [SEGMENTS] [SECONDS] [RMS_DEG]
# SEGMENTS: calm stretches of the video to use, in seconds, e.g. "28-55.4,0.5-10.5" (default); they are
# joined with short equal-power crossfades and resampled to 24 fps for SECONDS (default 40.1), then scaled
# so pan and tilt have RMS_DEG (default 0.17 deg: well under the measured ~0.6, the owner wants it subtle).
# TRACK.json (hand_track.py) marks the hand, which is left out: only the still background (laptop,
# desk, floor) is followed. Frame to frame, corner features are tracked (pyramidal Lucas-Kanade), a
# homography is fitted (RANSAC) and read as a camera rotation (pan, tilt, roll). The integrated rotation
# is split into the intended framing moves (zero-phase low-pass) and the shake (the rest).
# OUT.json: per 24 fps frame (from scene frame -1) the shake angles in radians [pan, tilt, roll].
import sys, json, math
import numpy as np
import cv2

video, track_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
SEGS = [tuple(float(v) for v in x.split('-')) for x in (sys.argv[4] if len(sys.argv) > 4 else '28-55.4,0.5-10.5').split(',')]
SECONDS = float(sys.argv[5]) if len(sys.argv) > 5 else 40.1
RMS = float(sys.argv[6]) if len(sys.argv) > 6 else 0.17
track = json.load(open(track_path))
cap = cv2.VideoCapture(video)
fps = cap.get(cv2.CAP_PROP_FPS)
W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
FOC = 1400.0
K = np.array([[FOC, 0, W/2], [0, FOC, H/2], [0, 0, 1]])
Ki = np.linalg.inv(K)
S = 0.5                                    # track at half size

def hand_mask(i, shape):
    m = np.full(shape, 255, np.uint8)
    fr = track[i] if i < len(track) else {}
    if 'img' in fr:
        P = np.array(fr['img'])[:, :2]*(shape[1], shape[0])
        # hand, plus the forearm out to the bottom/right edge it comes from
        w = P[0]; d = w-P[9]; d /= np.linalg.norm(d)+1e-9
        arm = [w+d*k*shape[0] for k in (0.3, 0.7, 1.2)]
        pts = np.vstack([P, arm]).astype(np.int32)
        hull = cv2.convexHull(pts)
        cv2.fillConvexPoly(m, hull, 0)
        m = cv2.erode(m, np.ones((41, 41), np.uint8))
    return m

def rot_angles(Hm):
    R = Ki@Hm@K
    U, _, Vt = np.linalg.svd(R)
    R = U@Vt
    if np.linalg.det(R) < 0:
        R = -R
    # small angles: pan about the image y axis, tilt about x, roll about the optical axis
    return np.array([math.atan2(R[0, 2], R[2, 2]), math.atan2(-R[1, 2], R[2, 2]), math.atan2(R[1, 0], R[0, 0])])

ok, prev = cap.read()
prev_g = cv2.cvtColor(cv2.resize(prev, None, fx=S, fy=S), cv2.COLOR_BGR2GRAY)
inc = [np.zeros(3)]
i = 0
while True:
    ok, fr = cap.read()
    if not ok:
        break
    i += 1
    g = cv2.cvtColor(cv2.resize(fr, None, fx=S, fy=S), cv2.COLOR_BGR2GRAY)
    m = hand_mask(i-1, g.shape)
    p0 = cv2.goodFeaturesToTrack(prev_g, 600, 0.01, 8, mask=m)
    a = np.zeros(3)
    if p0 is not None and len(p0) > 30:
        p1, st, _ = cv2.calcOpticalFlowPyrLK(prev_g, g, p0, None, winSize=(21, 21), maxLevel=3)
        good = st.ravel() == 1
        if good.sum() > 30:
            A = p0[good].reshape(-1, 2)/S; B = p1[good].reshape(-1, 2)/S
            Hm, inl = cv2.findHomography(A, B, cv2.RANSAC, 2.0)
            if Hm is not None and inl.sum() > 25:
                a = rot_angles(Hm)
    inc.append(a)
    prev_g = g
inc = np.array(inc)
# a frame where tracking failed copies its neighbours' motion
bad = np.all(inc == 0, 1)
for k in np.nonzero(bad)[0]:
    nb = inc[max(0, k-2):k+3][~bad[max(0, k-2):k+3]]
    if len(nb):
        inc[k] = nb.mean(0)
ang = np.cumsum(inc, 0)

def lowpass(x, sigma):
    n = int(sigma*4)
    k = np.exp(-0.5*(np.arange(-n, n+1)/sigma)**2); k /= k.sum()
    pad = np.pad(x, ((n, n), (0, 0)), mode='reflect')
    return np.stack([np.convolve(pad[:, c], k, mode='valid') for c in range(x.shape[1])], 1)

# framing moves (and the odd step when the phone was re-gripped) follow a running median, so a step does
# not leak into the shake; what is left above ~0.7 Hz is the hand's shake
def runmed(x, n):
    pad = np.pad(x, ((n, n), (0, 0)), mode='edge')
    return np.stack([np.median(pad[k:k+2*n+1], 0) for k in range(len(x))])
smooth = lowpass(runmed(ang, int(fps*0.7)), fps*0.15)
shake = ang-smooth
# join the calm stretches, resample to 24 fps
FPS_OUT = 24.0; XF = 0.5
parts = []
for a, b in SEGS:
    t = np.arange(a, b, 1/FPS_OUT)
    parts.append(np.stack([np.interp(t*fps, np.arange(len(shake)), shake[:, c]) for c in range(3)], 1))
out_sig = parts[0]
nx = int(XF*FPS_OUT)
for p_ in parts[1:]:
    w = np.linspace(0, 1, nx)[:, None]; w = w*w*(3-2*w)
    mix = ((1-w)*out_sig[-nx:]+w*p_[:nx])/np.sqrt((1-w)**2+w**2)
    out_sig = np.vstack([out_sig[:-nx], mix, p_[nx:]])
need = int(round(SECONDS*FPS_OUT))+2
if len(out_sig) < need:
    raise SystemExit(f'segments give {len(out_sig)/FPS_OUT:.1f} s, need {need/FPS_OUT:.1f} s')
out_sig = out_sig[:need]
out_sig -= out_sig.mean(0)
gain = math.radians(RMS)/np.sqrt((out_sig[:, :2]**2).mean())
out_sig *= gain
json.dump({'source_fps': fps, 'fps': FPS_OUT, 'focal': FOC, 'gain': gain, 'segments': SEGS,
           'note': 'camera rotation shake [pan, tilt, roll] in radians, frame k = scene frame k-1',
           'shake': out_sig.round(7).tolist()}, open(out, 'w'))
deg = np.degrees(out_sig)
print('frames', len(out_sig), 'gain', round(gain, 3), 'rms deg', deg.std(0).round(3), 'p99 abs', np.percentile(np.abs(deg), 99, axis=0).round(3))
