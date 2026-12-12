# MediaPipe hand landmarks of a phone video, for hand_fit.py.
#   python3 hand_track.py VIDEO OUT.json hand_landmarker.task   (pip install mediapipe; needs libEGL)
# Assumes a 1080x1920 30 fps video.
import sys, json, numpy as np, mediapipe as mp, subprocess
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision
video, out = sys.argv[1], sys.argv[2]
W,H=1080,1920
opt=vision.HandLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=sys.argv[3]),
    running_mode=vision.RunningMode.VIDEO, num_hands=1, min_hand_detection_confidence=0.3, min_tracking_confidence=0.3)
lm=vision.HandLandmarker.create_from_options(opt)
p=subprocess.Popen(['ffmpeg','-v','error','-i',video,'-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
res=[]; i=0
while True:
    b=p.stdout.read(W*H*3)
    if len(b)<W*H*3: break
    img=mp.Image(image_format=mp.ImageFormat.SRGB, data=np.frombuffer(b,np.uint8).reshape(H,W,3))
    r=lm.detect_for_video(img, int(i*1000/30))
    if r.hand_landmarks:
        res.append({'i':i,'hand':r.handedness[0][0].category_name,'score':r.handedness[0][0].score,
          'img':[[q.x,q.y,q.z] for q in r.hand_landmarks[0]],
          'world':[[q.x,q.y,q.z] for q in r.hand_world_landmarks[0]]})
    else: res.append({'i':i})
    i+=1
json.dump(res,open(out,'w'))
print(i, sum('img' in r for r in res))
