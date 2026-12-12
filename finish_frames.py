# Finished 1080x1920 frames from a folder of rendered EXRs (with their passes/): post2.finish, as PNG.
#   python3 finish_frames.py rend final        (frame number from each file name, NNNN.exr)
import glob, os, sys, cv2
from post2 import finish
src, dst = sys.argv[1], sys.argv[2]; os.makedirs(dst, exist_ok=True)
for p in sorted(glob.glob(src+'/[0-9][0-9][0-9][0-9].exr')):
    f = int(os.path.basename(p)[:4]); q = f'{dst}/{f:04d}.png'
    if not os.path.exists(q):
        cv2.imwrite(q, finish(p, f, f)[..., ::-1])
