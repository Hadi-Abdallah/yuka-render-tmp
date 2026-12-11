# Tracks the mouse cursor through laptop.mp4 and detects clicks.
# python3 track_cursor.py  ->  tex/cursor-track.json  (per frame: x, y in 0..1 of the recording, found flag;
#                                                       clicks: frame numbers)
# Clicks are inferred: the cursor comes to rest, and within a few frames the page changes right
# around the tip (a selection outline, a button state) while the cursor itself stays put.
import json, subprocess
from pathlib import Path
import cv2
import numpy as np

VIDEO = 'laptop.mp4'
W, H = 1800, 1012
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', VIDEO, '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                     capture_output=True, check=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W)
n = len(frames)

# Template: the macOS-style arrow in frame 0 (black body, white rim; tip at 1458, 681).
# Only cursor pixels are compared (dark body or bright rim), so the arrow is found the same
# over the white form, the purple cup or a black button. Every frame has a clear best match
# (worst best-match MSE ~3300 vs >5500 for any other spot), so no gap filling is needed.
x0, y0 = 1455, 674
tmpl = frames[0, y0:y0+36, x0:x0+26]
mask = ((tmpl < 70) | (tmpl > 242)).astype(np.uint8)
tip_offset = (3, 7)
track = []
for i in range(n):
    r = np.nan_to_num(cv2.matchTemplate(frames[i], tmpl, cv2.TM_SQDIFF, mask=mask) / mask.sum(), nan=1e9)
    v, _, (bx, by), _ = cv2.minMaxLoc(r)
    track.append({'frame': i, 'x': (bx+tip_offset[0])/W, 'y': (by+tip_offset[1])/H,
                  'found': bool(v < 4500), 'score': float(v)})

# Clicks. Every click in this recording happens while the cursor is at rest, and the page answers
# within a frame or two (selection ring, button press, section collapsing, name filled in).
# For each rest of >= 4 frames, the first frame whose surroundings change (cursor masked out) is
# the mouse-up; the button went down ~3 frames earlier. Rests with no change are just pauses.
pos = np.array([[t['x']*W, t['y']*H] for t in track])
speed = np.r_[0, np.linalg.norm(np.diff(pos, axis=0), axis=1)]
still = speed < 1.5
def local_change(i, x, y, rx=150, ry=80):
    a = frames[i-1, max(y-ry, 0):y+ry, max(x-rx, 0):x+rx].astype(np.int16)
    b = frames[i, max(y-ry, 0):y+ry, max(x-rx, 0):x+rx].astype(np.int16)
    m = np.ones(a.shape, bool)
    m[max(0, min(y, ry)-8):min(y, ry)+40, max(0, min(x, rx)-8):min(x, rx)+30] = False
    return (np.abs(a-b)[m] > 12).mean()
clicks, rests = [], []
i = 1
while i < n:
    if not still[i]:
        i += 1; continue
    j = i
    while j < n and still[j]:
        j += 1
    if j - i >= 4 and i > 1:
        rests.append([i, j-1])
        x, y = pos[i].astype(int)
        for k in range(i+1, min(j+1, n)):
            if local_change(k, x, y) > .015:
                clicks.append(k); break
    i = j

Path('tex').mkdir(exist_ok=True)
json.dump({'video': VIDEO, 'size': [W, H], 'fps': 24, 'track': track, 'clicks': clicks, 'rests': rests},
          open('tex/cursor-track.json', 'w'), indent=0)
print('frames', n, 'found', sum(t['found'] for t in track), 'clicks', clicks)
