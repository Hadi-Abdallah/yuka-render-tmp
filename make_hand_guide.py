# Guide video for filming the owner's real hand on a touchpad, in sync with laptop.mp4.
#   python3 make_hand_guide.py  ->  hand-guide.mp4 (1800x1012, 24 fps)
# The owner plays it full screen on their own laptop and keeps their own mouse pointer on the red ring
# (the cursor of the recording), tapping when the ring closes. Their finger then does exactly what the
# recording's cursor did. Layout: 4 s countdown, one white frame (sync mark, also seen on the laptop
# screen in the phone footage), then the 27 s recording with the guide drawn on top, then 2 s black.
import json, subprocess
from pathlib import Path
import numpy as np, cv2

HERE = Path(__file__).resolve().parent
d = json.load(open(HERE/'tex/cursor-track.json'))
path = json.load(open(HERE/'tex/finger-path.json'))
W, H = d['size']
taps = path['taps']                     # finger touches down here; the click shows on the next frame
clicks = d['clicks']
cap = cv2.VideoCapture(str(HERE/'laptop.mp4'))
out_p = HERE/'hand-guide.mp4'
ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}',
                       '-r', '24', '-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', str(out_p)],
                      stdin=subprocess.PIPE)
def put(img):
    ff.stdin.write(np.ascontiguousarray(img).tobytes())

font = cv2.FONT_HERSHEY_DUPLEX
for s in (3, 2, 1, 0):
    for k in range(24):
        img = np.zeros((H, W, 3), np.uint8)
        if s:
            cv2.putText(img, str(s), (W//2-60, H//2+70), font, 7, (255, 255, 255), 12, cv2.LINE_AA)
        cv2.putText(img, 'put your pointer on the red ring  -  tap when it closes', (W//2-560, H-90), font, 1.3,
                    (180, 180, 180), 2, cv2.LINE_AA)
        put(img)
put(np.full((H, W, 3), 255, np.uint8))          # sync flash
for i in range(len(d['track'])):
    ok, img = cap.read()
    if not ok:
        break
    t = d['track'][i]
    x, y = int(t['x']*W), int(t['y']*H)
    ov = img.copy()
    cv2.circle(ov, (x, y), 34, (40, 40, 255), 5, cv2.LINE_AA)
    # closing ring for the next tap: starts 1 s before, meets the cursor ring at the tap
    nxt = [k for k in taps if 0 <= k-i <= 24]
    if nxt:
        k = nxt[0]
        r = int(34+(k-i)*7)
        cv2.circle(ov, (x, y), r, (0, 200, 255), 4, cv2.LINE_AA)
        if k == i:
            cv2.circle(ov, (x, y), 34, (0, 200, 255), -1, cv2.LINE_AA)
    if any(0 <= i-k <= 3 for k in taps):
        cv2.putText(ov, 'TAP', (x+44, y-30), font, 1.6, (0, 200, 255), 3, cv2.LINE_AA)
    img = cv2.addWeighted(ov, 0.85, img, 0.15, 0)
    put(img)
for k in range(48):
    put(np.zeros((H, W, 3), np.uint8))
ff.stdin.close(); ff.wait()
print('wrote', out_p)
