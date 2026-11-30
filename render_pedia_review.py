from pathlib import Path
from mathutils import Vector
import bpy

scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=44
scene.cycles.use_denoising=True
scene.cycles.diffuse_bounces=max(5,scene.cycles.diffuse_bounces)
scene.render.resolution_percentage=53
scene.render.image_settings.file_format='PNG'
out=Path('notebook-review')
out.mkdir(exist_ok=True)
screen=bpy.data.materials['Continuous anti-reflective cover glass'].node_tree.nodes['Tablet playback']
assert screen.image and tuple(screen.image.size)==(1376,1032)
assert bpy.data.objects.get('Open Pedia pages with French school ruling')

def viewpoint(frame,position,target,lens,aperture):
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
    camera.data.dof.aperture_fstop=aperture

def render(name):
    scene.render.filepath=str((out/f'{name}.png').resolve())
    bpy.ops.render.render(write_still=True)

scene.render.use_persistent_data=True
viewpoint(924,(11.48,-7.33,4.06),(14.70,1.13,.67),33,3.15)
render('01-desk-and-tablet')
viewpoint(931,(11.76,-3.45,3.81),(13.39,.22,-.22),31,4.25)
render('02-pedia-open')

