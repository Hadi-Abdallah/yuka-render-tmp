from pathlib import Path

import bpy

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

