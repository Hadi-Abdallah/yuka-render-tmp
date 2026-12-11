# Drapes the second-desk curtain with Blender cloth physics at real scale (metres)
# and stores the settled shape in tex/curtain-drape.npz for rebuild_tablet_scene.py.
# blender -b --factory-startup --python-exit-code 1 -P curtain_sim.py
# Local frame: x along the rod (0 = bookcase side), y toward the window (+), z up from the floor.
import math, random, time
from pathlib import Path
import bpy, numpy as np

ROD = .551            # clip span on the rod, m
FABRIC = 1.20         # flat fabric width, m (2.2x fullness)
TOP, LENGTH = 2.40, 2.392   # top edge height and finished length: hem floats ~8 mm above the floor
CLIPS = 10
COLS, ROWS = 120, 160
SETTLE = 190
rng = random.Random(2412)

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, SETTLE
scene.gravity = (0, 0, -9.81)

# Flat fabric: centred on the rod, tiny alternating ripple so each bay between clips
# chooses to fall toward or away from the room the way a hung curtain does.
bay = FABRIC/(CLIPS-1)
verts, uvs = [], []
for j in range(ROWS+1):
    v = j/ROWS
    for i in range(COLS+1):
        u = i/COLS
        s = u*FABRIC
        y = .004*math.sin(math.pi*s/bay) + .0015*math.sin(9.1*s+2.3*v)
        verts.append((s-FABRIC/2+ROD/2, y, TOP-(1-v)*LENGTH))
        uvs.append((u, v))
faces = [(j*(COLS+1)+i, j*(COLS+1)+i+1, (j+1)*(COLS+1)+i+1, (j+1)*(COLS+1)+i)
         for j in range(ROWS) for i in range(COLS)]
mesh = bpy.data.meshes.new('Curtain drape')
mesh.from_pydata(verts, [], faces)
uv = mesh.uv_layers.new(name='UVMap')
for loop in mesh.loops:
    uv.data[loop.index].uv = uvs[loop.vertex_index]
cloth = bpy.data.objects.new('Curtain drape', mesh)
scene.collection.objects.link(cloth)

# Ring clips: each grips ~2 cm of the top hem. Clip positions jitter by a few mm, like real rings.
pin = cloth.vertex_groups.new(name='Clips')
stiff = cloth.vertex_groups.new(name='Heading and hem')
targets = {}
clip_x = []
for c in range(CLIPS):
    s = c*bay
    i0 = round(s/FABRIC*COLS)
    rod_x = c*ROD/(CLIPS-1) + (rng.uniform(-.004, .004) if 0 < c < CLIPS-1 else 0)
    clip_x.append(rod_x)
    for di in (-1, 0, 1):
        i = min(max(i0+di, 0), COLS)
        for j in (ROWS, ROWS-1):
            k = j*(COLS+1)+i
            targets[k] = (rod_x + (i-i0)*.006, rng.uniform(-.002, .002), TOP - (ROWS-j)*LENGTH/ROWS)
pin.add(list(targets), 1.0, 'REPLACE')
for j in range(ROWS+1):
    w = 1.0 if j >= ROWS-3 else (.8 if j <= 4 else 0)   # 4 cm heading tape, 6 cm double hem
    if w:
        stiff.add([j*(COLS+1)+i for i in range(COLS+1)], w, 'REPLACE')

# The clips slide from the flat fabric positions to their places on the rod.
cloth.shape_key_add(name='Basis')
gathered = cloth.shape_key_add(name='On the rod')
for k, p in targets.items():
    gathered.data[k].co = p
gathered.value = 0
gathered.keyframe_insert('value', frame=1)
gathered.value = 1
gathered.keyframe_insert('value', frame=45)

mod = cloth.modifiers.new('Cloth', 'CLOTH')
st = mod.settings
st.quality = 10
st.mass = .16                     # ~250 g/m2 linen blend over 19k vertices, scaled for stability
st.air_damping = 1.6
st.tension_stiffness = st.compression_stiffness = 22
st.shear_stiffness = 8
st.bending_stiffness = 1.1
st.bending_stiffness_max = 9
st.vertex_group_bending = 'Heading and hem'
st.tension_damping = st.compression_damping = 6
st.shear_damping = 6
st.bending_damping = .6
st.vertex_group_mass = 'Clips'
st.pin_stiffness = 2
cs = mod.collision_settings
cs.use_collision = True
cs.distance_min = .004
cs.use_self_collision = True
cs.self_distance_min = .0035
cs.self_friction = 8
cs.collision_quality = 4
mod.point_cache.frame_start, mod.point_cache.frame_end = 1, SETTLE

def collider(name, loc, size):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.scale = size
    ob.modifiers.new('Collision', 'COLLISION')
    ob.collision.thickness_outer = .004
    ob.collision.cloth_friction = 6
    return ob

collider('Floor', (ROD/2, 0, -.05), (3, 3, .1))
collider('Window reveal and wall', (ROD/2, .043+.05, 1.2), (3, .1, 3))
# Bookcase and wardrobe sides start clear of the flat fabric and close in once it is gathered.
for name, final_x, start_x in (('Wardrobe side', ROD+.012+.05, FABRIC/2+ROD/2+.12),
                               ('Bookcase side', -.012-.05, ROD/2-FABRIC/2-.12)):
    side = collider(name, (start_x, -.27, 1.2), (.1, .64, 3))
    side.keyframe_insert('location', frame=40)
    side.location.x = final_x
    side.keyframe_insert('location', frame=100)

# A soft draught early on breaks the symmetry between bays, then dies away completely.
bpy.ops.object.effector_add(type='TURBULENCE', location=(ROD/2, -.4, 1.2))
turb = bpy.context.object
turb.field.strength = 1.6
turb.field.size = .45
turb.field.seed = 31
turb.field.keyframe_insert('strength', frame=20)
turb.field.strength = 0
turb.field.keyframe_insert('strength', frame=95)

t0 = time.time()
for f in range(1, SETTLE+1):
    scene.frame_set(f)
    if f % 25 == 0:
        print(f'frame {f}  {time.time()-t0:.0f} s', flush=True)

dg = bpy.context.evaluated_depsgraph_get()
ev = cloth.evaluated_get(dg)
m = ev.to_mesh()
co = np.empty(len(m.vertices)*3, np.float32)
m.vertices.foreach_get('co', co)
co = co.reshape(-1, 3) @ np.array(cloth.matrix_world.to_3x3()).T.astype(np.float32)
Path('tex').mkdir(exist_ok=True)
np.savez_compressed('tex/curtain-drape.npz', co=co, faces=np.array(faces, np.int32),
                    uv=np.array(uvs, np.float32), clips=np.array(clip_x, np.float32))
print('settled', co.min(0), co.max(0), f'{time.time()-t0:.0f} s')
