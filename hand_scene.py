# Puts the user's right hand on the Dell touchpad and animates it from the laptop recording.
#   exec()'d inside room.blend / room-tablet-v2.blend with globals base_dir; see hand_preview.py.
# Needs room-assets from fetch_room_assets.py (hand base mesh, jersey scan) and tex/cursor-track.json.
#
# The index fingertip follows hand_motion.py's finger path on the pad (the cursor in the screen recording
# is the result of that finger), the thumb clicks the left button, the wrist rests on the desk in front
# of the laptop and the forearm, in a charcoal knit sleeve, runs back to the lower right of the frame.
import bpy, math, json, sys
import numpy as np
from mathutils import Matrix, Vector, Euler

exec(open(base_dir+'/hand_build.py').read())
exec(open(base_dir+'/hand_pose.py').read())
sys.path.insert(0, base_dir)
import hand_motion

PAD_C = Vector((-0.42, -0.7025, 0.002))           # touch area centre on the pad's top surface
BTN = ((-0.96, -0.46), (-1.06, -0.95), 0.003)      # left button (x range, y range, top z), inset a little
DESK_Z = -0.185
REACH_FWD = 0.14                                  # hand sits 14 mm further forward than the relaxed index needs (thumb over the button)
SKIN_SRGB = (172, 121, 92)

BASE = {  # relaxed touchpad pose: index forward, the others curled under a little, thumb out to the side
    'index.1': (-6,), 'index.2': (-20,), 'index.3': (-12,),
    'middle.1': (-16, -2), 'middle.2': (-38,), 'middle.3': (-20,),
    'ring.1': (-20, -4), 'ring.2': (-44,), 'ring.3': (-22,),
    'pinky.1': (-22, -7), 'pinky.2': (-46,), 'pinky.3': (-22,),
    'thumb.1': (0, 0), 'thumb.2': (-6,), 'thumb.3': (-8,),
}

def lin(c):
    c = c/255
    return c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4

def lowpass(x, tau):
    """zero-phase exponential smoothing along axis 0"""
    a = 1-math.exp(-1/tau)
    y = x.copy()
    for i in range(1, len(y)):
        y[i] = y[i-1]+a*(x[i]-y[i-1])
    for i in range(len(y)-2, -1, -1):
        y[i] = y[i+1]+a*(y[i]-y[i+1])
    return y

# ---------------------------------------------------------------- materials
def node(nt, kind, loc, **inputs):
    n = nt.nodes.new(kind); n.location = loc
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n

def attr_node(nt, name, loc, out='Fac'):
    a = nt.nodes.new('ShaderNodeAttribute'); a.attribute_name = name; a.location = loc
    return a.outputs[out]

def math_node(nt, op, a, b=None, loc=(0, 0), clamp=False):
    m = nt.nodes.new('ShaderNodeMath'); m.operation = op; m.location = loc; m.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            m.inputs[i].default_value = v
        else:
            nt.links.new(v, m.inputs[i])
    return m.outputs[0]

def mix_rgb(nt, fac, a, b, loc, blend='MIX'):
    m = nt.nodes.new('ShaderNodeMix'); m.data_type = 'RGBA'; m.blend_type = blend; m.location = loc
    for sock, v in ((m.inputs[0], fac), (m.inputs[6], a), (m.inputs[7], b)):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = v
        else:
            nt.links.new(v, sock)
    return m.outputs[2]

def skin_material():
    m = bpy.data.materials.new('Hand skin')
    nt = m.node_tree; L = nt.links
    bsdf = nt.nodes['Principled BSDF']
    rest = attr_node(nt, 'rest', (-1600, 0), 'Vector')
    dorsal = attr_node(nt, 'dorsal', (-1600, -200))
    jt = attr_node(nt, 'joint_t', (-1600, -400))
    jk = attr_node(nt, 'joint_k', (-1600, -600))
    bed = attr_node(nt, 'nailbed', (-1600, -800))
    base = tuple(lin(c) for c in SKIN_SRGB)+(1,)
    palm = (lin(205), lin(150), lin(122), 1)
    # mottling: two scales of noise in rest space so it sticks to the skin
    n1 = node(nt, 'ShaderNodeTexNoise', (-1300, 300), Scale=9.0, Detail=4.0, Roughness=0.55)
    L.new(rest, n1.inputs['Vector'])
    n2 = node(nt, 'ShaderNodeTexNoise', (-1300, 100), Scale=55.0, Detail=3.0, Roughness=0.6)
    L.new(rest, n2.inputs['Vector'])
    mott = math_node(nt, 'MULTIPLY_ADD', n1.outputs['Fac'], 0.5, (-1100, 300))
    mott.node.inputs[2].default_value = 0.75     # ~0.98..1.25
    col = mix_rgb(nt, n2.outputs['Fac'], (base[0]*0.93, base[1]*0.9, base[2]*0.9, 1), (base[0]*1.06, base[1]*1.05, base[2]*1.04, 1), (-900, 200))
    col = mix_rgb(nt, mott, col, (1, 1, 1, 1), (-700, 200), 'MULTIPLY')
    # palm side lighter and pinker
    palmf = math_node(nt, 'MULTIPLY_ADD', dorsal, -2.2, (-1300, -200)); palmf.node.inputs[2].default_value = -0.35
    palmf = math_node(nt, 'MINIMUM', palmf, 1.0, (-1150, -200)); palmf = math_node(nt, 'MAXIMUM', palmf, 0.0, (-1000, -200))
    col = mix_rgb(nt, palmf, col, palm, (-500, 200))
    # darker, slightly redder knuckles on the back of the fingers
    g = math_node(nt, 'DIVIDE', jt, 0.07, (-1300, -400))
    g = math_node(nt, 'MULTIPLY', g, g, (-1150, -400))
    g = math_node(nt, 'MULTIPLY', g, -1.0, (-1000, -400))
    g = math_node(nt, 'EXPONENT', g, None, (-850, -400))
    dors = math_node(nt, 'MULTIPLY_ADD', dorsal, 2.5, (-1150, -250)); dors.node.inputs[2].default_value = -0.4
    dors = math_node(nt, 'MINIMUM', dors, 1.0, (-1000, -250)); dors = math_node(nt, 'MAXIMUM', dors, 0.0, (-850, -250))
    knk = math_node(nt, 'MULTIPLY', g, dors, (-700, -400))
    jk_on = math_node(nt, 'GREATER_THAN', jk, 0.5, (-850, -600))
    knk = math_node(nt, 'MULTIPLY', knk, jk_on, (-550, -400))
    col = mix_rgb(nt, math_node(nt, 'MULTIPLY', knk, 0.55, (-400, -400)), col, (base[0]*0.72, base[1]*0.6, base[2]*0.58, 1), (-300, 200))
    # nail beds: pink under the plate
    col = mix_rgb(nt, bed, col, (lin(214), lin(140), lin(130), 1), (-100, 200))
    L.new(col, bsdf.inputs['Base Color'])
    bsdf.subsurface_method = 'RANDOM_WALK_SKIN'
    bsdf.inputs['Subsurface Weight'].default_value = 1.0
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.38, 0.2)
    bsdf.inputs['Subsurface Scale'].default_value = 0.018
    bsdf.inputs['Specular IOR Level'].default_value = 0.42
    bsdf.inputs['Sheen Weight'].default_value = 0.12
    bsdf.inputs['Sheen Roughness'].default_value = 0.35
    rough = math_node(nt, 'MULTIPLY_ADD', n2.outputs['Fac'], 0.16, (-300, -100)); rough.node.inputs[2].default_value = 0.36
    rough = math_node(nt, 'ADD', rough, math_node(nt, 'MULTIPLY', palmf, 0.08, (-450, -150)), (-150, -100))
    L.new(rough, bsdf.inputs['Roughness'])
    # micro relief: pores, the fine cross-hatched skin lines, crease lines over the joints
    vor = node(nt, 'ShaderNodeTexVoronoi', (-1300, -900), Scale=320.0, Randomness=1.0)
    vor.feature = 'F1'
    L.new(rest, vor.inputs['Vector'])
    pores = math_node(nt, 'POWER', vor.outputs['Distance'], 0.5, (-1100, -900))
    w1 = node(nt, 'ShaderNodeTexWave', (-1300, -1100), Scale=95.0, Distortion=6.0, Detail=3.0)
    w1.bands_direction = 'DIAGONAL'
    L.new(rest, w1.inputs['Vector'])
    w2 = node(nt, 'ShaderNodeTexWave', (-1300, -1300), Scale=110.0, Distortion=5.0, Detail=3.0)
    w2.bands_direction = 'Z'
    L.new(rest, w2.inputs['Vector'])
    hatch = math_node(nt, 'MINIMUM', w1.outputs['Fac'], w2.outputs['Fac'], (-1100, -1150))
    # joint creases: bands across the finger at joint_t, distorted by noise; dorsal: many fine lines,
    # palmar: one or two deep folds
    nz = node(nt, 'ShaderNodeTexNoise', (-1300, -1500), Scale=40.0, Detail=2.0)
    L.new(rest, nz.inputs['Vector'])
    jd = math_node(nt, 'ADD', jt, math_node(nt, 'MULTIPLY', nz.outputs['Fac'], 0.012, (-1100, -1500)), (-950, -1450))
    lines = math_node(nt, 'MULTIPLY', jd, 2*math.pi/0.016, (-800, -1450))
    lines = math_node(nt, 'COSINE', lines, None, (-650, -1450))
    lines = math_node(nt, 'MULTIPLY', lines, knk, (-500, -1450))
    deep = math_node(nt, 'DIVIDE', jd, 0.006, (-800, -1650)); deep = math_node(nt, 'MULTIPLY', deep, deep, (-650, -1650))
    deep = math_node(nt, 'MULTIPLY', deep, -1.0, (-500, -1650)); deep = math_node(nt, 'EXPONENT', deep, None, (-350, -1650))
    deep = math_node(nt, 'MULTIPLY', deep, math_node(nt, 'MULTIPLY', palmf, jk_on, (-500, -1750)), (-200, -1650))
    h = math_node(nt, 'MULTIPLY_ADD', pores, 0.5, (-900, -1000)); h.node.inputs[2].default_value = 0.0
    h = math_node(nt, 'ADD', h, math_node(nt, 'MULTIPLY', hatch, 0.35, (-900, -1150)), (-700, -1000))
    h = math_node(nt, 'ADD', h, math_node(nt, 'MULTIPLY', lines, 0.25, (-350, -1450)), (-500, -1000))
    h = math_node(nt, 'SUBTRACT', h, math_node(nt, 'MULTIPLY', deep, 1.2, (-100, -1650)), (-300, -1000))
    bump = node(nt, 'ShaderNodeBump', (-100, -800), Strength=0.22, Distance=0.0012)
    L.new(h, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    # crease lines also darken a touch
    return m

def nail_material():
    m = bpy.data.materials.new('Fingernail')
    nt = m.node_tree; L = nt.links
    bsdf = nt.nodes['Principled BSDF']
    uv = node(nt, 'ShaderNodeUVMap', (-1200, 0))
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); sep.location = (-1000, 0)
    L.new(uv.outputs['UV'], sep.inputs[0])
    v = sep.outputs['Y']; u = sep.outputs['X']
    plate = (lin(222), lin(165), lin(150), 1)
    lunula = (lin(232), lin(205), lin(195), 1)
    edge = (lin(238), lin(228), lin(212), 1)
    # lunula: half moon at the cuticle end, wider in the middle
    uc = math_node(nt, 'SUBTRACT', u, 0.5, (-800, 100)); uc = math_node(nt, 'MULTIPLY', uc, uc, (-650, 100))
    lun = math_node(nt, 'ADD', v, math_node(nt, 'MULTIPLY', uc, 0.9, (-500, 100)), (-350, 100))
    lun = math_node(nt, 'LESS_THAN', lun, 0.2, (-200, 100))
    fe = math_node(nt, 'GREATER_THAN', v, 0.88, (-200, -100))
    col = mix_rgb(nt, math_node(nt, 'MULTIPLY', lun, 0.6, (-50, 100)), plate, lunula, (100, 100))
    col = mix_rgb(nt, fe, col, edge, (300, 100))
    L.new(col, bsdf.inputs['Base Color'])
    bsdf.inputs['Roughness'].default_value = 0.28
    bsdf.inputs['Coat Weight'].default_value = 0.35
    bsdf.inputs['Coat Roughness'].default_value = 0.2
    bsdf.inputs['Subsurface Weight'].default_value = 0.4
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.5, 0.35)
    bsdf.inputs['Subsurface Scale'].default_value = 0.006
    # faint ridges along the nail
    r = math_node(nt, 'MULTIPLY', u, 70.0, (-800, -300)); r = math_node(nt, 'SINE', r, None, (-650, -300))
    nz = node(nt, 'ShaderNodeTexNoise', (-800, -500), Scale=30.0)
    L.new(uv.outputs['UV'], nz.inputs['Vector'])
    r = math_node(nt, 'MULTIPLY', r, nz.outputs['Fac'], (-500, -300))
    bump = node(nt, 'ShaderNodeBump', (-300, -300), Strength=0.08, Distance=0.0005)
    L.new(r, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return m

def knit_material():
    m = bpy.data.materials.new('Charcoal knit sleeve')
    nt = m.node_tree; L = nt.links
    bsdf = nt.nodes['Principled BSDF']
    uv = node(nt, 'ShaderNodeUVMap', (-1400, 0))
    def tex(kind, loc, noncolor=True):
        t = nt.nodes.new('ShaderNodeTexImage'); t.location = loc
        t.image = bpy.data.images.load(str(JERSEY/f'jersey_melange_{kind}_2k.jpg'), check_existing=True)
        if noncolor:
            t.image.colorspace_settings.name = 'Non-Color'
        L.new(uv.outputs['UV'], t.inputs['Vector'])
        return t
    d = tex('diff', (-1100, 300), False)
    # the scan is blue melange: keep its light/dark heather, make it charcoal
    hsv = node(nt, 'ShaderNodeHueSaturation', (-800, 300), Saturation=0.15, Value=0.17)
    L.new(d.outputs['Color'], hsv.inputs['Color'])
    cuff = attr_node(nt, 'cuff', (-1100, 600))
    col = mix_rgb(nt, math_node(nt, 'MULTIPLY', cuff, 0.25, (-700, 600)), hsv.outputs['Color'], (0.012, 0.012, 0.013, 1), (-500, 300))
    L.new(col, bsdf.inputs['Base Color'])
    r = tex('rough', (-1100, 0))
    rr = math_node(nt, 'MULTIPLY_ADD', r.outputs['Color'], 0.3, (-800, 0)); rr.node.inputs[2].default_value = 0.68
    L.new(rr, bsdf.inputs['Roughness'])
    bsdf.inputs['Sheen Weight'].default_value = 0.35
    bsdf.inputs['Sheen Roughness'].default_value = 0.45
    bsdf.inputs['Sheen Tint'].default_value = (0.55, 0.55, 0.6, 1)
    bsdf.inputs['Specular IOR Level'].default_value = 0.25
    n = tex('nor_gl', (-1100, -300))
    nm = node(nt, 'ShaderNodeNormalMap', (-800, -300), Strength=0.9)
    L.new(n.outputs['Color'], nm.inputs['Color'])
    # ribbed cuff: knit ribs along the sleeve
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); sep.location = (-1100, -600)
    L.new(uv.outputs['UV'], sep.inputs[0])
    rib = math_node(nt, 'MULTIPLY', sep.outputs['X'], 2*math.pi*2.9/0.028, (-900, -600))
    rib = math_node(nt, 'SINE', rib, None, (-750, -600))
    rib = math_node(nt, 'MULTIPLY', rib, cuff, (-600, -600))
    bump = node(nt, 'ShaderNodeBump', (-400, -450), Strength=0.6, Distance=0.004)
    L.new(rib, bump.inputs['Height'])
    L.new(nm.outputs['Normal'], bump.inputs['Normal'])
    L.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return m

# ---------------------------------------------------------------- sleeve
def build_sleeve(arm, hand_ob, joints):
    """knit sleeve over the forearm and upper arm, in rest (armature) space: the arm runs along -Y
    from the wrist. Cross sections follow the hand mesh's forearm stub plus ease, with bunching
    folds above the ribbed cuff."""
    P = np.array([v.co for v in hand_ob.data.vertices])
    w = _s(WRIST)
    L_f = FOREARM_LEN*HAND_SCALE; L_u = UPPERARM_LEN*HAND_SCALE
    cuff_y = w.y-0.40
    def section(y):
        sel = np.abs(P[:, 1]-y) < 0.03
        if sel.sum() < 8:
            return None
        q = P[sel]
        return ((q[:, 0].min()+q[:, 0].max())/2, (q[:, 2].min()+q[:, 2].max())/2,
                (q[:, 0].max()-q[:, 0].min())/2, (q[:, 2].max()-q[:, 2].min())/2)
    stub_end = P[:, 1].min()+0.04
    s0 = section(cuff_y); s1 = section(max(stub_end, cuff_y-0.25))
    rng = np.random.default_rng(3)
    nring = 64; nseg = 90
    length = L_f-0.40+L_u
    verts = []; cuffw = []; fw = []
    fold_ph = rng.random((12, 3))*2*math.pi
    for i in range(nseg+1):
        t = i/nseg*length              # distance from the cuff edge up the arm
        y = cuff_y-t
        a_f = t/(L_f-0.40)             # 0 at cuff .. 1 at elbow
        if t < 0.25:
            cx, cz, ax, az = s0
        else:
            k = min(1, (t-0.25)/0.3)
            cx = s0[0]+(s1[0]-s0[0])*k; cz = s0[2-1]+(s1[1]-s0[1])*k
            ax = s0[2]+(s1[2]-s0[2])*k; az = s0[3]+(s1[3]-s0[3])*k
        ax = max(ax, 0.0)+0.02*min(1, t/0.4); az = az+0.02*min(1, t/0.4)
        # the forearm thickens toward the elbow, then the upper arm
        grow = min(1.0, a_f)
        ax += 0.12*grow**1.3; az += 0.10*grow**1.3
        if a_f > 1:
            ax = ax+0.06*min(1, (a_f-1)*3); az = az+0.10*min(1, (a_f-1)*3)
        ease_ = 0.035+0.03*min(1, t/0.8)        # sweater ease over the skin
        incuff = t < 0.55
        if incuff:
            ease_ = 0.018+0.01*(t/0.55)
        for j in range(nring):
            th = 2*math.pi*j/nring
            # folds: bunched rings above the cuff, fading up the forearm
            f = 0.0
            if 0.5 < t < 2.0:
                amp = 0.022*math.sin(math.pi*(t-0.5)/1.5)
                for k in range(3):
                    f += amp*math.sin(t*2*math.pi/(0.20+0.05*k)+fold_ph[k, 0]+0.9*math.sin(th*(k+1)+fold_ph[k, 1]))*(0.6+0.4*math.cos(th-fold_ph[k, 2]))
                f = max(f, -0.012)
            r_x = ax+ease_+f; r_z = az+ease_+f
            # bottom flattens a little (lies on the desk / gravity)
            x = cx+r_x*math.cos(th)
            z = cz+r_z*math.sin(th)*(0.85 if math.sin(th) < 0 else 1.0)
            verts.append((x, y, z))
            cuffw.append(1.0 if incuff else 0.0)
            fw.append(a_f)
    faces = []
    for i in range(nseg):
        for j in range(nring):
            a = i*nring+j; b = i*nring+(j+1) % nring
            faces.append((a, b, b+nring, a+nring))
    me = bpy.data.meshes.new('Knit sleeve')
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    uv = me.uv_layers.new(name='UVMap')
    circ = 2*math.pi*0.33
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            i, j = divmod(vi, nring)
            # seam on the underside; last column wraps to j=nring
            jj = j
            if poly.vertices[0] % nring > nring//2 and j == 0:
                jj = nring
            uv.data[li].uv = (jj/nring*circ/2.9, i/nseg*length/2.76)
    a = me.attributes.new('cuff', 'FLOAT', 'POINT'); a.data.foreach_set('value', np.array(cuffw, np.float32))
    ob = bpy.data.objects.new('Knit sleeve', me)
    hand_ob.users_collection[0].objects.link(ob)
    gF = ob.vertex_groups.new(name='forearm'); gU = ob.vertex_groups.new(name='upperarm')
    for vi, af in enumerate(fw):
        u = float(np.clip((af-0.93)/0.14, 0, 1))
        if u < 1: gF.add([vi], 1-u, 'REPLACE')
        if u > 0: gU.add([vi], u, 'REPLACE')
    sol = ob.modifiers.new('Knit thickness', 'SOLIDIFY'); sol.thickness = 0.022; sol.offset = 1; sol.use_rim = True
    ob.modifiers.new('Armature', 'ARMATURE').object = arm
    sub = ob.modifiers.new('Subdivision', 'SUBSURF'); sub.levels = 1; sub.render_levels = 2
    return ob

# ---------------------------------------------------------------- kinematics
def contact_local(arm, hand_ob, bone, along=0.62):
    """palmar skin point of a fingertip in its bone's rest frame (x side, y along, z back of the finger)"""
    b = arm.data.bones[bone]
    inv = b.matrix_local.inverted()
    g = hand_ob.vertex_groups[bone].index
    best = None
    for v in hand_ob.data.vertices:
        w = sum(x.weight for x in v.groups if x.group == g)
        if w < 0.6:
            continue
        p = inv @ v.co
        if abs(p.y-along*b.length) < 0.03 and abs(p.x) < 0.03:
            if best is None or p.z < best.z:
                best = p
    return Vector((0, along*b.length, best.z if best else -0.06))

def wrist_bottom_local(hand_ob):
    P = np.array([v.co for v in hand_ob.data.vertices])
    w = _s(WRIST)
    sel = np.abs(P[:, 1]-(w.y-0.10)) < 0.04
    q = P[sel]
    i = np.argmin(q[:, 2])
    return Vector(q[i])

def point_world(arm, hand_M, angles, bone, local):
    return fk(arm, hand_M, angles, bone) @ local

def solve_chain(arm, hand_M, angles, bones, params, target, contact, local, reg, lim):
    """damped least squares on a few finger angles so the contact point reaches target"""
    x = np.array(params, float)
    def build(x):
        a = dict(angles); bones(a, x); return a
    for _ in range(14):
        a = build(x)
        p = np.array(point_world(arm, hand_M, a, contact, local))
        r = p-np.array(target)
        if np.linalg.norm(r) < 1e-4:
            break
        J = np.zeros((3, len(x)))
        for k in range(len(x)):
            dx = x.copy(); dx[k] += 0.5
            J[:, k] = (np.array(point_world(arm, hand_M, build(dx), contact, local))-p)/0.5
        JJ = J.T@J
        A = JJ+0.05*np.diag(np.diag(JJ))+np.diag(reg)*1e-4
        x = x-np.linalg.solve(A, J.T@r)
        x = np.clip(x, lim[:, 0], lim[:, 1])
    return build(x), x

def animate(arm, hand_ob, sleeve, frames=None, path=None):
    path = path or hand_motion.plan(Path(base_dir)/'tex/cursor-track.json')
    n = path['n']
    pos = np.array(path['pos_cm'])*0.1
    lift = np.array(path['lift_cm'])*0.1
    thumb_h = np.array(path['thumb_cm'])*0.1
    P = np.stack([PAD_C.x+pos[:, 0], PAD_C.y+pos[:, 1], np.full(n, PAD_C.z)], 1)
    # the hand follows the fingertip slowly and only partly; the finger does the rest
    lp = lowpass(P, 5.0); anchor = lowpass(P, 45.0)
    Href = anchor+0.8*(lp-anchor)
    rng = np.random.default_rng(11)
    drift = np.stack([lowpass(rng.normal(0, 1, n), 25.0) for _ in range(6)], 1)
    drift /= np.abs(drift).max(0)
    hand_rest = arm.data.bones['hand'].matrix_local
    ci = contact_local(arm, hand_ob, 'index.3')
    ct = contact_local(arm, hand_ob, 'thumb.3', 0.8)
    wb = wrist_bottom_local(hand_ob)
    c_rest = point_world(arm, hand_rest, BASE, 'index.3', ci)     # rest (armature) space
    L_f = FOREARM_LEN*HAND_SCALE; L_u = UPPERARM_LEN*HAND_SCALE
    w_rest = _s(WRIST)
    def solve_frame(f, shift, prev_ix, prev_th):
        H = Vector(Href[f])+Vector((shift[0], shift[1], 0))
        dx_cm = (H.x-PAD_C.x)*10
        yaw = math.radians(14-1.6*dx_cm+1.2*drift[f, 0])
        roll = math.radians(9+1.5*drift[f, 1])
        def hand_matrix(pitch):
            # rigid move G of the rest hand: base-pose index contact -> H, then yaw/pitch/roll about it
            R = (Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(pitch, 4, 'X') @ Matrix.Rotation(roll, 4, 'Y'))
            return Matrix.Translation(H+Vector((drift[f, 2], drift[f, 3], 0))*0.004) @ R @ Matrix.Translation(-c_rest+Vector((0, REACH_FWD, 0)))
        # pitch so that the bottom of the wrist rests on the desk (or the laptop edge if over it);
        # pitching the fingers up lowers the wrist
        lo, hi = math.radians(-35), math.radians(40)
        for _ in range(30):
            mid = (lo+hi)/2
            pwb = hand_matrix(mid) @ wb
            floor = DESK_Z if pwb.y < -1.18 else 0.0
            if pwb.z-(floor+0.006) > 0:
                lo = mid
            else:
                hi = mid
        pitch = (lo+hi)/2
        G = hand_matrix(pitch)
        hand_M = G @ hand_rest
        # index fingertip on the target (+ lift)
        T = Vector(P[f])+Vector((0, 0, lift[f]))
        def set_index(a, x):
            a['index.1'] = (x[0], x[2]); a['index.2'] = (x[1],); a['index.3'] = (0.55*x[1],)
        ang = dict(BASE)
        # other fingers: small sympathetic movement + slow independent drift
        for k, fn in enumerate(('middle', 'ring', 'pinky')):
            for j in (1, 2, 3):
                b0 = BASE[f'{fn}.{j}']
                ang[f'{fn}.{j}'] = (b0[0]+2.5*drift[f, 4+(k % 2)]*(1 if j < 3 else 0.5),)+tuple(b0[1:])
        ang, prev_ix = solve_chain(arm, hand_M, ang, set_index, prev_ix, T, 'index.3', ci,
                                   reg=[0.002, 0.002, 0.004], lim=np.array([[-55, 20], [-95, -2], [-14, 12]]))
        # thumb: rests over the left button, presses it on clicks
        base_t = point_world(arm, hand_M, ang, 'thumb.3', ct)
        bx = min(max(base_t.x, BTN[0][0]), BTN[0][1]); by = min(max(base_t.y, BTN[1][0]), BTN[1][1])
        Tt = Vector((bx, by, BTN[2]+thumb_h[f]))
        def set_thumb(a, x):
            a['thumb.1'] = (x[0], x[1]); a['thumb.2'] = (x[2],); a['thumb.3'] = (x[2],)
        ang, prev_th = solve_chain(arm, hand_M, ang, set_thumb, prev_th, Tt, 'thumb.3', ct,
                                   reg=[0.003, 0.003, 0.003], lim=np.array([[-45, 30], [-40, 40], [-60, 28]]))
        miss = Tt-point_world(arm, hand_M, ang, 'thumb.3', ct)
        return G, hand_M, ang, prev_ix, prev_th, miss, pitch, dx_cm

    # pass 1: where the thumb cannot reach the button, the whole hand has to sit further forward;
    # smooth that shift over time
    shift = np.zeros((n, 2))
    for it in range(2):
        need = np.zeros((n, 2))
        pi_, pt_ = np.array([-6, -20, 0.0]), np.array([0, 0, -6.0])
        for f in range(n):
            *_, pi_, pt_, miss, _, _ = solve_frame(f, shift[f], pi_, pt_)
            need[f] = (miss.x, miss.y)
        shift = shift+lowpass(lowpass(need*1.1, 4.0), 4.0)
    frames = range(n) if frames is None else frames
    log = []
    prev_ix = np.array([-6, -20, 0.0]); prev_th = np.array([0, 0, -6.0])
    for f in frames:
        G, hand_M, ang, prev_ix, prev_th, miss, pitch, dx_cm = solve_frame(f, shift[f], prev_ix, prev_th)
        reach = miss.length
        # forearm: from the wrist back to the elbow on the desk, toward the lower right
        W = G @ w_rest
        E_z = DESK_Z+0.36
        dz = E_z-W.z
        dirh = Vector((0.68, -1.0, 0)).normalized()
        dirh.rotate(Matrix.Rotation(math.radians(-0.8*dx_cm), 3, 'Z'))
        horiz = math.sqrt(max(L_f**2-dz**2, 0.1))
        E = Vector((W.x+dirh.x*horiz, W.y+dirh.y*horiz, E_z))
        def bone_frame(head, tail, up):
            y = (tail-head).normalized()
            x = y.cross(up).normalized(); z = x.cross(y)
            M = Matrix((x, y, z)).transposed().to_4x4(); M.translation = head
            return M
        hand_up = (hand_M.to_3x3() @ Vector((0, 0, 1)))
        fore_M = bone_frame(E, W, hand_up)
        S = E+Vector((1.55, -0.85, 1.45)).normalized()*L_u
        upper_M = bone_frame(S, E, Vector((0, 0, 1)))
        apply_pose(arm, hand_M, ang, fore_M, upper_M)
        key_pose(arm, f)
        dev = math.degrees((W-E).angle(hand_M.to_3x3() @ Vector((0, 1, 0))))
        log.append((f, 'pitch', round(math.degrees(pitch), 1), 'wrist', round(dev, 1), 'thumb miss mm', round(reach*100, 1), 'shift mm', tuple(np.round(shift[f]*100, 1)), 'index', tuple(np.round(prev_ix, 1)), 'thumb', tuple(np.round(prev_th, 1))))
    return log

def setup(frames=None):
    arm, ob, joints = build_hand()
    nails = build_nails(arm, ob, joints)
    sleeve = build_sleeve(arm, ob, joints)
    ob.data.materials.append(skin_material())
    nm = nail_material()
    for n in nails:
        n.data.materials.append(nm)
    sleeve.data.materials.append(knit_material())
    log = animate(arm, ob, sleeve, frames)
    return arm, ob, nails, sleeve, log
