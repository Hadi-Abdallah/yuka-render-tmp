# What a phone camera does that a CG camera does not. exec()'d by rebuild_tablet_scene.py before it
# saves room-tablet-v2.blend (globals: bpy, base_dir as a Path), or run on its own:
#   blender -b room-tablet-v2.blend -P filmed_look.py            (applies and saves)
# 1. Handheld shake: the camera's rotation shake is the owner's own, measured from their phone video
#    (shake_from_video.py -> tex/handheld-shake.json), kept subtle; it replaces room2.py's noise shake
#    and continues over the second-desk part of the take, which had none.
# 2. One autofocus hunt when the camera moves in on the phone (focus overshoots, comes back, settles,
#    with the slight lens breathing phone lenses have).
# 3. Screens: moire. The render writes where each camera pixel lands on each panel (AOVs) and a depth
#    pass; moire.py samples the panel's sub-pixel grid at the camera's pixels (see below).
# 4. The phone's screen is off (black glass); near the end a notification wakes it, then it dims and
#    goes off again (tex/lockscreen.png and tex/lockscreen-card.png from lockscreen.py).
import bpy, math, json, os
import numpy as np
from pathlib import Path
from mathutils import Vector, Matrix, Euler, noise

_base = Path(str(base_dir)) if 'base_dir' in globals() else Path(bpy.data.filepath).parent
FPS = 24
SCENE = bpy.context.scene
CAM = SCENE.camera
SHAKE_LIMIT = math.radians(0.45)     # soft limit: the odd re-grip jolt is kept, but small
WAKE_S, DIM_S, OFF_S = 20.8, 25.0, 25.7
AF_T0 = 21.95                        # the phone close-up key is at 22.8 s

# ------------------------------------------------------------------ 1. shake
TL, LX = 27.0, 3.0
def _nz1(t, s_): return noise.noise(Vector((t, s_*17.3, s_*5.1)))
def _shake0(t, s_, a): return a*(_nz1(t*.55, s_)*1.0+_nz1(t*1.5, s_+9)*.42+_nz1(t*4.3, s_+21)*.10)
def _shake(t, s_, a):   # room2.py's
    t = t % TL; w = max(0., (t-(TL-LX))/LX); w = w*w*(3-2*w)
    return _shake0(t, s_, a) if w == 0 else ((1-w)*_shake0(t, s_, a)+w*_shake0(t-TL, s_, a))/math.sqrt((1-w)**2+w*w)

def handheld():
    data = json.load(open(_base/'tex/handheld-shake.json'))
    sh = np.array(data['shake'])
    sh = SHAKE_LIMIT*np.tanh(sh/SHAKE_LIMIT)
    f0, f1 = -1, SCENE.frame_end+1
    samples = []
    for f in range(f0, f1+1):
        SCENE.frame_set(f)
        samples.append((CAM.location.copy(), CAM.rotation_euler.copy()))
    # every frame gets a key below, which replaces the sparse path keys
    prev = None
    for k, f in enumerate(range(f0, f1+1)):
        loc, rot = samples[k]
        t = f/FPS
        rot = rot.copy()
        if f <= 648:
            # take room2.py's noise out of the rotation (its slow position sway stays: breathing)
            rot.x -= _shake(t, 4, .0065); rot.y -= _shake(t, 5, .0075); rot.z -= _shake(t, 6, .0065)
        else:
            # the second-desk part had no sway at all: continue room2.py's, fading in after frame 648
            ramp = min(1.0, (f-648)/33.0); ramp = ramp*ramp*(3-2*ramp)
            loc = loc+Vector((_shake0(t-TL, 1, .10), _shake0(t-TL, 2, .07), _shake0(t-TL, 3, .085)))*ramp
        pan, tilt, roll = sh[min(len(sh)-1, k)]
        R = rot.to_matrix() @ (Matrix.Rotation(tilt, 3, 'X') @ Matrix.Rotation(-pan, 3, 'Y') @ Matrix.Rotation(roll, 3, 'Z'))
        e = R.to_euler('XYZ', prev) if prev is not None else R.to_euler('XYZ')
        prev = e
        CAM.location = loc; CAM.rotation_euler = e
        CAM.keyframe_insert('location', frame=f); CAM.keyframe_insert('rotation_euler', frame=f)
    print('filmed_look: handheld shake on', f1-f0+1, 'frames')

# ------------------------------------------------------------------ 2. autofocus hunt
def af_hunt():
    cd = CAM.data
    f0 = int(round(AF_T0*FPS))-2; f1 = int(round((AF_T0+1.4)*FPS))
    base = []
    for f in range(f0-1, f1+2):
        SCENE.frame_set(f)
        base.append((f, cd.dof.focus_distance, cd.lens))
    for f, d, lens in base:
        t = f/FPS-AF_T0
        if t <= 0:
            off = 0.0
        else:
            # the phone's focus lags the move in, runs past the screen, comes back and settles
            on = min(1.0, t/0.12)
            off = on*0.11*math.sin(2*math.pi*t/0.62)*math.exp(-t/0.38)
        cd.dof.focus_distance = d*(1+off)
        cd.lens = lens*(1-0.045*off)            # focus breathing: a little wider when focusing far
        cd.dof.keyframe_insert('focus_distance', frame=f)
        cd.keyframe_insert('lens', frame=f)
    print('filmed_look: AF hunt frames', f0, f1)

# ------------------------------------------------------------------ 3. screens: UV passes for moire
# A path tracer averages a panel's pixel grid away inside each camera pixel, so there is no moire in the
# render itself. A phone sensor samples it and the grid beats against the sensor's own pixels. So each
# screen writes where on its panel every camera pixel lands (an AOV: u*c, v*c, c with c the coverage),
# the render keeps a depth pass, and moire.py (run by post2.py) samples each panel's sub-pixel grid at
# the camera's pixel centres, where the screen is in focus.
SCREENS = {'lscreen': ('scr_laptop', None), 'pscreen': ('scr_phone', None),
           'Continuous anti-reflective cover glass': ('scr_tablet', 'Display UV')}
def screen_aovs():
    vl = SCENE.view_layers[0]
    vl.use_pass_z = True
    for mat_name, (aov, uvmap) in SCREENS.items():
        if mat_name not in bpy.data.materials:
            continue
        if aov not in [a.name for a in vl.aovs]:
            x = vl.aovs.add(); x.name = aov; x.type = 'COLOR'
        nt = bpy.data.materials[mat_name].node_tree; N = nt.nodes; L = nt.links
        if any(n.type == 'OUTPUT_AOV' for n in N):
            continue
        if uvmap:
            uv = N.new('ShaderNodeUVMap'); uv.uv_map = uvmap; uvs = uv.outputs['UV']
        else:
            uvs = N.new('ShaderNodeTexCoord').outputs['UV']
        sep = N.new('ShaderNodeSeparateXYZ'); L.new(uvs, sep.inputs[0])
        comb = N.new('ShaderNodeCombineColor')
        L.new(sep.outputs[0], comb.inputs[0]); L.new(sep.outputs[1], comb.inputs[1]); comb.inputs[2].default_value = 1.0
        o = N.new('ShaderNodeOutputAOV'); o.aov_name = aov
        L.new(comb.outputs[0], o.inputs['Color'])
    print('filmed_look: screen UV passes', [a.name for a in vl.aovs])

def pass_outputs():
    """the screen UV passes and depth go to their own 32-bit EXRs next to each frame (a multilayer EXR
    from this Blender keeps only Combined): compositor File Output, directory and file name set per frame
    by the render script (node label 'SCREEN PASSES'); the picture itself still goes out as before"""
    ng = SCENE.compositing_node_group
    if ng is None:
        ng = bpy.data.node_groups.new('Filmed look passes', 'CompositorNodeTree')
        SCENE.compositing_node_group = ng
    if any(n.label == 'SCREEN PASSES' for n in ng.nodes):
        return
    rl = next((n for n in ng.nodes if n.bl_idname == 'CompositorNodeRLayers'), None) or ng.nodes.new('CompositorNodeRLayers')
    if not any(n.bl_idname == 'NodeGroupOutput' for n in ng.nodes):
        if not any(i.in_out == 'OUTPUT' for i in ng.interface.items_tree if hasattr(i, 'in_out')):
            ng.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        go = ng.nodes.new('NodeGroupOutput'); ng.links.new(rl.outputs['Image'], go.inputs[0])
    fo = ng.nodes.new('CompositorNodeOutputFile'); fo.label = 'SCREEN PASSES'
    fo.format.media_type = 'IMAGE'; fo.format.file_format = 'OPEN_EXR'; fo.format.color_depth = '32'; fo.format.exr_codec = 'ZIP'
    fo.directory = '//passes/'; fo.file_name = 'frame_'
    for nm in ['Depth']+[a for a, _ in SCREENS.values()]:
        fo.file_output_items.new('FLOAT' if nm == 'Depth' else 'RGBA', nm)
        ng.links.new(rl.outputs[nm], fo.inputs[nm])

def camera_table():
    """lens, focus distance and f-number of every frame, for moire.py (depth of field decides where
    the grid can show)"""
    cd = CAM.data; rows = {}; pose = {}   # pose: location + euler, for make_sound.py
    for f in range(SCENE.frame_start, SCENE.frame_end+1):
        SCENE.frame_set(f)
        rows[f] = [round(cd.lens, 4), round(cd.dof.focus_distance, 5), round(cd.dof.aperture_fstop, 4)]
        mw = CAM.matrix_world; e = mw.to_euler()
        pose[f] = [round(x, 5) for x in (*mw.translation, *e)]
    json.dump({'sensor_height_mm': cd.sensor_height, 'sensor_fit': cd.sensor_fit, 'unit_mm': 100.0,
               'frames': rows, 'pose': pose,
               'phone': [round(x, 4) for x in sum((bpy.data.objects['pscreen'].matrix_world @ Vector(c) for c in bpy.data.objects['pscreen'].bound_box), Vector())/8]}, open(_base/'tex/camera-frames.json', 'w'))

# ------------------------------------------------------------------ 4. phone: off, then a notification
def phone_notification():
    m = bpy.data.materials['pscreen']; nt = m.node_tree; N = nt.nodes; L = nt.links
    if any(n.label == 'SCREEN ON' for n in N):
        return
    b = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
    tx = next(n for n in N if n.type == 'TEX_IMAGE')
    lock = bpy.data.images.load(str(_base/'tex/lockscreen.png'), check_existing=True)
    card = bpy.data.images.load(str(_base/'tex/lockscreen-card.png'), check_existing=True)
    tx.image = lock
    # off glass is black: the screen picture is light, not paint
    for l in list(b.inputs['Base Color'].links):
        L.remove(l)
    b.inputs['Base Color'].default_value = (0.002, 0.002, 0.0025, 1)
    # the card drops in from the top and fades in (as the lock screen does)
    uv = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); L.new(uv.outputs['UV'], mp.inputs['Vector'])
    ct = N.new('ShaderNodeTexImage'); ct.image = card; ct.extension = 'CLIP'; ct.interpolation = 'Cubic'
    L.new(mp.outputs['Vector'], ct.inputs['Vector'])
    over = N.new('ShaderNodeMix'); over.data_type = 'RGBA'; over.blend_type = 'MIX'
    alpha = N.new('ShaderNodeMath'); alpha.operation = 'MULTIPLY'
    L.new(ct.outputs['Alpha'], alpha.inputs[0])
    emis_in = b.inputs['Emission Color'].links[0].from_node     # tint node fed by the screen picture
    # composite the card over the lock screen right after the texture
    for l in list(tx.outputs['Color'].links):
        to = l.to_socket
        if l.to_node is over:
            continue
        L.remove(l); L.new(over.outputs[2], to)
    L.new(tx.outputs['Color'], over.inputs[6]); L.new(ct.outputs['Color'], over.inputs[7]); L.new(alpha.outputs[0], over.inputs[0])
    # screen on/off: a value that scales the emission strength
    onv = N.new('ShaderNodeValue'); onv.label = 'SCREEN ON'
    st = b.inputs['Emission Strength'].links[0].from_socket
    mul = N.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'
    L.new(st, mul.inputs[0]); L.new(onv.outputs[0], mul.inputs[1]); L.new(mul.outputs[0], b.inputs['Emission Strength'])
    def key(sock, t, v, interp='BEZIER'):
        sock.default_value = v; sock.keyframe_insert('default_value', frame=t*FPS)
    on = onv.outputs[0]
    key(on, 0, 0.0); key(on, WAKE_S, 0.0); key(on, WAKE_S+0.15, 1.0); key(on, DIM_S, 1.0)
    key(on, DIM_S+0.35, 0.35); key(on, OFF_S, 0.35); key(on, OFF_S+0.12, 0.0)
    a_in = alpha.inputs[1]
    key(a_in, 0, 0.0); key(a_in, WAKE_S+0.10, 0.0); key(a_in, WAKE_S+0.45, 1.0)
    loc = mp.inputs['Location']
    loc.default_value = (0, 0.06, 0); loc.keyframe_insert('default_value', frame=(WAKE_S+0.10)*FPS)
    loc.default_value = (0, 0.0, 0); loc.keyframe_insert('default_value', frame=(WAKE_S+0.55)*FPS)
    # the movie no longer plays on the phone
    tx.image_user.use_auto_refresh = False
    print('filmed_look: phone off, notification', WAKE_S, '-', OFF_S, 's')

def apply():
    if SCENE.get('filmed_look'):          # already applied (the shake and the focus hunt would double)
        camera_table(); return
    SCENE['filmed_look'] = 1
    handheld()
    af_hunt()
    screen_aovs()
    pass_outputs()
    phone_notification()
    camera_table()

if __name__ == '__main__' and 'base_dir' not in globals():
    apply()
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
elif 'base_dir' in globals():
    apply()
