import os
from pathlib import Path
import bpy

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 9
scene.cycles.use_denoising = True
scene.render.resolution_percentage = 28
scene.render.image_settings.file_format = 'PNG'
out = Path('motion')
out.mkdir(exist_ok=True)
frames = range(548, 961, 3)
shard = int(os.environ['RENDER_SHARD'])
for index in range(shard,len(frames),10):
    scene.frame_set(frames[index])
    scene.render.filepath = str((out/f'{index:04d}.png').resolve())
    bpy.ops.render.render(write_still=True)

