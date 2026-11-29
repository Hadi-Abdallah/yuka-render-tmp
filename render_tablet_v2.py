from pathlib import Path

import bpy
from mathutils import Vector

scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=40
scene.cycles.use_denoising=True
scene.render.resolution_percentage=49
scene.render.image_settings.file_format='PNG'
out=Path('preview')
out.mkdir(exist_ok=True)
for material, still in [('lscreen','laptop-frame.jpg'),('pscreen','phone-frame.jpg')]:
    node=next(n for n in bpy.data.materials[material].node_tree.nodes if n.type=='TEX_IMAGE')
    node.image=bpy.data.images.load(str(Path(still).resolve()),check_existing=True)

screen=bpy.data.materials['Continuous anti-reflective cover glass'].node_tree.nodes['Tablet playback']
assert screen.image and screen.image.source=='MOVIE' and screen.image_user.frame_duration>1
for frame, name in [(825,'01-room'),(960,'02-tablet')]:
    scene.frame_set(frame)
    scene.render.filepath=str((out/f'{name}.png').resolve())
    bpy.ops.render.render(write_still=True)

# A product angle shows the shade and its light on the wood beside the tablet.
scene.frame_set(924)
camera=scene.camera.copy()
camera.data=scene.camera.data.copy()
scene.collection.objects.link(camera)
camera.animation_data_clear()
camera.data.animation_data_clear()
scene.camera=camera
camera.location=(11.2,-7.80,3.54)
aim=Vector((14.40,1.79,1.13))
direction=aim-camera.location
camera.rotation_euler=direction.to_track_quat('-Z','Y').to_euler()
camera.data.lens=32
camera.data.dof.focus_distance=direction.length
camera.data.dof.aperture_fstop=2.5
scene.render.filepath=str((out/'04-lamp.png').resolve())
bpy.ops.render.render(write_still=True)

