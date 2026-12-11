# Preview stills of the touchpad hand in the film scene.
#   blender -b room-tablet-v2.blend -P hand_preview.py -- film:330,film:560,close:450
# view:frame or view:first-last pairs. film = the clip's camera (focus moved to the touchpad); close = a nearer camera,
# as if the phone filming were held just over the shoulder; macro = a close look at the hand. The phone and its stand are hidden
# (NOPHONE=0 keeps them). Output: OUT/hand_<view>_<frame>.exr and .jpg (through post2.py).
# Env: PCT (default 35), SPP (default 24), OUT (default preview/)
import os, sys, subprocess
from pathlib import Path
import bpy
from mathutils import Vector

base_dir = str(Path(__file__).resolve().parent)
shots = []
for x in sys.argv[sys.argv.index('--')+1].split(','):
    v, f = x.split(':')
    a, _, b = f.partition('-')
    shots += [(v, k) for k in range(int(a), int(b or a)+1)]
scene = bpy.context.scene
exec(open(base_dir+'/hand_scene.py').read())

if os.environ.get('NOPHONE', '1') == '1':
    def hide(o):
        o.hide_render = True; o.hide_viewport = True
        for c in o.children:
            hide(c)
    hide(bpy.data.objects['yaw'])

frames = sorted({f for _, f in shots})
arm, ob, nails, sleeve, log = setup(frames)
for row in log:
    print('POSE', row)

scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = int(os.environ.get('SPP', 24))
scene.cycles.use_denoising = True
scene.render.resolution_percentage = int(os.environ.get('PCT', 35))
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_depth = '16'
out = Path(os.environ.get('OUT', 'preview')); out.mkdir(exist_ok=True)
film = scene.camera
focus = bpy.data.objects.new('Hand focus', None); scene.collection.objects.link(focus)
focus.location = (-0.42, -0.95, 0.15)
film.data.dof.focus_object = focus
close = bpy.data.objects.new('Close camera', film.data.copy()); scene.collection.objects.link(close)
close.data.animation_data_clear()
close.data.dof.focus_object = focus
close.location = (0.55, -4.9, 2.55)
close.rotation_euler = (Vector((-0.45, -0.75, 0.05))-close.location).to_track_quat('-Z', 'Y').to_euler()
macro = bpy.data.objects.new('Hand macro camera', film.data.copy()); scene.collection.objects.link(macro)
macro.data.animation_data_clear(); macro.data.lens = 55
macro.data.dof.focus_object = None; macro.data.dof.focus_distance = 3.25; macro.data.dof.aperture_fstop = 5.6
macro.location = (0.55, -3.65, 1.85)
macro.rotation_euler = (Vector((-0.42, -1.3, 0.05))-macro.location).to_track_quat('-Z', 'Y').to_euler()
cams = {'film': film, 'close': close, 'macro': macro}
exrs = []
for view, f in shots:
    scene.frame_set(f)
    scene.camera = cams[view]
    p = str((out/f'hand_{view}_{f:04d}.exr').resolve())
    exrs.append(p)
    if os.path.exists(p):
        continue
    scene.render.filepath = p
    bpy.ops.render.render(write_still=True)
subprocess.run(['python3', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import cv2, post2; '
                '[cv2.imwrite(p[:-4] + ".jpg", post2.finish(p)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 93]) '
                'for p in sys.argv[2:]]', base_dir, *exrs], check=True)
