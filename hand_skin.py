# Skin detail from the owner's phone video, step 2 of 2: bakes it into the hand's own UV layout.
#   blender -b --factory-startup -P hand_skin.py -- FIT.json PREPDIR FRAME[,FRAME...] OUT.png [SIZE]
# FIT.json from hand_fit.py (rig pose and camera of every fitted frame), PREPDIR from hand_skin_prep.py.
# For each frame the rig takes the owner's pose, a camera is put where the phone was, and Cycles bakes
# into the hand's UVs: the frame's skin detail seen through that camera, its skin mask, and how squarely
# and unoccluded each texel faces the phone (a point light at the lens, diffuse direct). The frames are
# blended by that weight; texels no frame saw stay neutral (1.0). Writes OUT.npy (detail) and
# OUT-weight.npy; `python3 hand_skin_prep.py --finish OUT.png` turns them into OUT.png (16-bit RGB, detail/2).
import bpy, sys, json, math, os
import numpy as np
from pathlib import Path
from mathutils import Matrix, Vector

base_dir = str(Path(__file__).resolve().parent)
exec(open(base_dir+'/hand_build.py').read())
exec(open(base_dir+'/hand_pose.py').read())

argv = sys.argv[sys.argv.index('--')+1:]
fit = json.load(open(argv[0]))
prep = Path(argv[1])
frames = [int(x) for x in argv[2].split(',')]
out = argv[3]
SIZE = int(argv[4]) if len(argv) > 4 else 2048
FOC = fit['focal']; IW, IH = fit['size']

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 4
scene.cycles.use_denoising = False
arm, ob, joints = build_hand()
me = ob.data
me.uv_layers.active = me.uv_layers['UVMap']
for m in ob.modifiers:
    if m.type == 'SUBSURF':
        m.levels = m.render_levels = 2
        m.uv_smooth = 'PRESERVE_BOUNDARIES'
rest_hand = arm.data.bones['hand'].matrix_local.copy()

cam_data = bpy.data.cameras.new('phone')
cam = bpy.data.objects.new('phone', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
light_data = bpy.data.lights.new('lens light', 'POINT')
light_data.energy = 100.0; light_data.shadow_soft_size = 0.0
light = bpy.data.objects.new('lens light', light_data)
scene.collection.objects.link(light)
cam_data.lens_unit = 'MILLIMETERS'; cam_data.sensor_fit = 'HORIZONTAL'; cam_data.sensor_width = 36.0
cam_data.lens = FOC/IW*36.0
scene.render.resolution_x, scene.render.resolution_y = IW, IH
cam_data.clip_start = 0.01

# --- material: emission of the frame seen through the phone camera
mat = bpy.data.materials.new('projected skin')
mat.use_nodes = True
nt = mat.node_tree; N = nt.nodes; L = nt.links
for n in list(N):
    N.remove(n)
outn = N.new('ShaderNodeOutputMaterial')
emit = N.new('ShaderNodeEmission')
tc = N.new('ShaderNodeTexCoord'); tc.object = cam
sep = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sep.inputs[0])
def mnode(op, a, b):
    n = N.new('ShaderNodeMath'); n.operation = op
    for i, v in enumerate((a, b)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            L.new(v, n.inputs[i])
    return n.outputs[0]
negz = mnode('MULTIPLY', sep.outputs['Z'], -1.0)
U = mnode('DIVIDE', mnode('ADD', mnode('MULTIPLY', mnode('DIVIDE', sep.outputs['X'], negz), FOC), IW/2), IW)
# image row from the top: FOC*(-y)/(-z)+IH/2 ; texture V counts from the bottom
vrow = mnode('ADD', mnode('MULTIPLY', mnode('DIVIDE', sep.outputs['Y'], negz), -FOC), IH/2)
V = mnode('SUBTRACT', 1.0, mnode('DIVIDE', vrow, IH))
comb = N.new('ShaderNodeCombineXYZ'); L.new(U, comb.inputs[0]); L.new(V, comb.inputs[1])
src = N.new('ShaderNodeTexImage'); src.interpolation = 'Linear'; src.extension = 'CLIP'
L.new(comb.outputs[0], src.inputs['Vector'])
L.new(src.outputs['Color'], emit.inputs['Color'])
emit.inputs['Strength'].default_value = 1.0
diff = N.new('ShaderNodeBsdfDiffuse'); diff.inputs['Color'].default_value = (1, 1, 1, 1)
L.new(emit.outputs[0], outn.inputs['Surface'])
target = N.new('ShaderNodeTexImage')
img = bpy.data.images.new('bake', SIZE, SIZE, alpha=False, float_buffer=True)
img.colorspace_settings.name = 'Non-Color'
target.image = img
N.active = target
me.materials.clear(); me.materials.append(mat)

def bake(kind):
    img.pixels.foreach_set(np.zeros(SIZE*SIZE*4, np.float32))
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    if kind == 'EMIT':
        L.new(emit.outputs[0], outn.inputs['Surface'])
        bpy.ops.object.bake(type='EMIT', margin=0, use_clear=True)
    else:
        L.new(diff.outputs[0], outn.inputs['Surface'])
        bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT'}, margin=0, use_clear=True)
    px = np.empty(SIZE*SIZE*4, np.float32); img.pixels.foreach_get(px)
    return px.reshape(SIZE, SIZE, 4)[..., :3].copy()

def load(path, colorspace='Non-Color'):
    im = bpy.data.images.load(str(path), check_existing=False)
    im.colorspace_settings.name = colorspace
    return im

acc = np.zeros((SIZE, SIZE, 3)); wsum = np.zeros((SIZE, SIZE)); wpow = np.zeros((SIZE, SIZE))
POW = float(os.environ.get('SKIN_POW', 8))
names = None
for f in frames:
    rs = fit['frames'].get(str(f))
    if rs is None:
        print('no fit for', f); continue
    if names is None:
        names = list(rs['angles'])
    angles = {}
    for k, v in rs['angles'].items():
        b, i = k.split(':')
        c = list(angles.get(b, (0.0, 0.0, 0.0))); c[int(i)] = v; angles[b] = tuple(c)
    apply_pose(arm, rest_hand, angles)
    # camera: OpenCV p_cam = R p + t  ->  Blender camera matrix (looks down -Z, +Y up)
    R = Matrix(rs['R']); t = Vector(rs['t'])
    Rt = R.transposed()
    M = Rt.to_4x4(); M.translation = -(Rt @ t)
    cam.matrix_world = M @ Matrix.Diagonal((1, -1, -1, 1))
    light.location = M.translation
    bpy.context.view_layer.update()
    ratio_im = load(prep/f'ratio-{f}.png'); mask_im = load(prep/f'mask-{f}.png')
    src.image = ratio_im
    detail = bake('EMIT')*2.0
    src.image = mask_im
    mask = bake('EMIT')[..., 0]
    vis = bake('DIFFUSE')[..., 0]
    # normalise the lens light: irradiance ~ cos/r^2; r is about the same over the hand
    covered = vis > 0
    if covered.any():
        vis = vis/np.percentile(vis[covered], 98)
    w = np.clip(vis, 0, 1)**2*np.clip((mask-0.5)*2, 0, 1)
    # frames never line up to the pixel: averaging them smears hair and pores, so each texel takes its
    # detail mostly from the frame that saw it best (a steep power of the weight), with soft seams
    we = w**POW
    acc += np.clip(detail, 0.5, 1.6)*we[..., None]; wsum += w; wpow += we
    bpy.data.images.remove(ratio_im); bpy.data.images.remove(mask_im)
    print('BAKED', f, 'texels', int((w > 0.05).sum()), flush=True)

res = np.where(wpow[..., None] > 1e-9, acc/np.maximum(wpow, 1e-12)[..., None], 1.0)
# fade to neutral where only glancing views saw the skin
conf = np.clip(wsum/0.6, 0, 1)[..., None]
res = 1.0+(res-1.0)*conf
# Blender's image writer would push these values through the view transform: hand them over as raw
# arrays (bottom row first, as Blender stores pixels) and let hand_skin_prep.py --finish write the PNGs
np.save(out.replace('.png', '.npy'), res.astype(np.float32))
np.save(out.replace('.png', '-weight.npy'), wsum.astype(np.float32))
print('DONE')
