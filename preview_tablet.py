import bpy, os
s=bpy.context.scene
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=12;s.cycles.use_denoising=True
s.render.resolution_percentage=35;s.render.image_settings.file_format='PNG';s.render.film_transparent=False
for name in ('lscreen','pscreen'):
 m=bpy.data.materials.get(name)
 if m:
  nodes=[n for n in m.node_tree.nodes if n.type=='TEX_IMAGE']
  f='laptop-frame.jpg' if name=='lscreen' else 'phone-frame.jpg'
  if nodes and os.path.exists(f):nodes[0].image=bpy.data.images.load(os.path.abspath(f),check_existing=True)
os.makedirs('preview',exist_ok=True)
for f in (740,850,960):
 s.frame_set(f);s.render.filepath=f'preview/frame-{f}.png';bpy.ops.render.render(write_still=True)

