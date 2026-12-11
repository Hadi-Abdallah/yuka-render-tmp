# Fast preview stills of the second desk.
# blender -b room-tablet-v2.blend -P preview_second_desk.py -- desk,pedia,room
# Output: <view>.exr (scene-linear) and <view>.jpg (through post2.py, like the final clip).
# Env: PCT (resolution %, default 35), SPP (samples, default 24), HQ=1 (100 %, 128 spp), OUT (default preview/)
import os, sys
from pathlib import Path
from mathutils import Vector
import bpy

views = (sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'desk').split(',')
hq = os.environ.get('HQ') == '1'
scene = bpy.context.scene
original = scene.camera
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 128 if hq else int(os.environ.get('SPP', 24))
scene.cycles.use_adaptive_sampling = True
scene.cycles.use_denoising = True
scene.cycles.denoiser = 'OPENIMAGEDENOISE'
scene.cycles.diffuse_bounces = max(5, scene.cycles.diffuse_bounces)
scene.render.resolution_percentage = 100 if hq else int(os.environ.get('PCT', 35))
scene.render.use_persistent_data = True
# Scene-linear EXR, then the film's own camera finish (post2.py), so previews look like the clip.
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_depth = '16'
scene.render.image_settings.exr_codec = 'ZIP'
out = Path(os.environ.get('OUT', 'preview'))
out.mkdir(exist_ok=True)

# Same viewpoints as render_pedia_review.py, plus the animated scene camera.
VIEWS = {
    'desk':  (924, (11.48, -7.33, 4.06), (14.70, 1.13, .67), 33, 3.15),
    'pedia': (931, (11.76, -3.45, 3.81), (13.39, .22, -.22), 31, 4.25),
    'room':  (924, None, None, None, None),
    'curtain': (924, (13.2, 1.0, 4.2), (16.3, 15.3, 2.2), 28, 5.6),
    'tablet':  (924, (13.9, -3.6, 1.9), (16.1, 1.4, .70), 45, 4.0),
    'cable':   (924, (16.2, -4.6, 2.6), (19.2, 1.8, -1.2), 32, 5.6),
    'legs':    (924, (9.6, -9.5, -2.2), (15.2, 1.3, -4.4), 28, 5.6),
}

def viewpoint(frame, position, target, lens, aperture):
    scene.frame_set(frame)
    if position is None:
        scene.camera = original
        return
    camera = bpy.data.objects.get('Preview camera')
    if camera is None:
        camera = original.copy()
        camera.name = 'Preview camera'
        camera.data = original.data.copy()
        camera.animation_data_clear()
        camera.data.animation_data_clear()
        scene.collection.objects.link(camera)
    scene.camera = camera
    camera.location = position
    direction = Vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = lens
    camera.data.dof.focus_distance = direction.length
    camera.data.dof.aperture_fstop = aperture

for name in views:
    viewpoint(*VIEWS[name])
    scene.render.filepath = str((out / f'{name}.exr').resolve())
    bpy.ops.render.render(write_still=True)

import subprocess
repo = str(Path(__file__).resolve().parent)
exrs = [str((out / f'{name}.exr').resolve()) for name in views]
subprocess.run(['python3', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import cv2, post2; '
                '[cv2.imwrite(p[:-4] + ".jpg", post2.finish(p)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 93]) '
                'for p in sys.argv[2:]]', repo, *exrs], check=True)
