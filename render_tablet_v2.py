from pathlib import Path
import os

import bpy
from mathutils import Vector

scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=46
scene.cycles.use_denoising=True
scene.render.resolution_percentage=52
scene.render.image_settings.file_format='PNG'
out=Path('preview')
out.mkdir(exist_ok=True)
for material, still in [('lscreen','laptop-frame.jpg'),('pscreen','phone-frame.jpg')]:
    node=next(n for n in bpy.data.materials[material].node_tree.nodes if n.type=='TEX_IMAGE')
    node.image=bpy.data.images.load(str(Path(still).resolve()),check_existing=True)

screen=bpy.data.materials['Continuous anti-reflective cover glass'].node_tree.nodes['Tablet playback']
assert screen.image and screen.image.source=='MOVIE' and tuple(screen.image.size)==(1376,1032)


def render(name):
    scene.render.filepath=str((out/f'{name}.png').resolve())
    bpy.ops.render.render(write_still=True)


def detail_camera(frame, position, target, lens, fstop):
    scene.frame_set(frame)
    camera=scene.camera.copy()
    camera.data=scene.camera.data.copy()
    scene.collection.objects.link(camera)
    camera.animation_data_clear()
    camera.data.animation_data_clear()
    scene.camera=camera
    camera.location=position
    direction=Vector(target)-camera.location
    camera.rotation_euler=direction.to_track_quat('-Z','Y').to_euler()
    camera.data.lens=lens
    camera.data.dof.focus_distance=direction.length
    camera.data.dof.aperture_fstop=fstop


if os.environ.get('STILL_GROUP')=='details':
    detail_camera(922,(11.10,-5.55,.55),(13.54,-.87,-1.06),46,4.0)
    render('05-drawer')
    detail_camera(931,(10.85,-2.90,3.51),(13.14,1.61,.36),47,3.5)
    render('06-paper')
else:
    for frame, name in [(825,'01-room'),(960,'02-tablet')]:
        scene.frame_set(frame)
        render(name)
    detail_camera(924,(11.2,-7.80,3.54),(14.40,1.79,1.13),32,3.1)
    render('04-lamp')

