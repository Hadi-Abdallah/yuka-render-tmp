# Puts the user's right hand on the Dell touchpad and animates it from the laptop recording.
#   exec()'d inside room.blend / room-tablet-v2.blend with globals base_dir; see hand_preview.py.
# Needs room-assets from fetch_room_assets.py (hand base mesh, jersey scan) and tex/cursor-track.json.
#
# The index fingertip follows hand_motion.py's finger path on the pad (the cursor in the screen recording
# is the result of that finger), the thumb clicks the left button, the wrist rests on the desk in front
# of the laptop and the forearm, in a charcoal knit sleeve, runs back to the lower right of the frame.
import bpy, math, json, sys, os
import numpy as np
from mathutils import Matrix, Vector, Euler

exec(open(base_dir+'/hand_build.py').read())
exec(open(base_dir+'/hand_pose.py').read())
sys.path.insert(0, base_dir)
import hand_motion

PAD_C = Vector((-0.42, -0.7025, 0.002))           # touch area centre on the pad's top surface
FINGER_Y = 0.07                                   # the finger works 7 mm above the pad centre (hand stays clear of the front edge)
BTN = ((-0.96, -0.46), (-1.06, -0.95), 0.003)      # left button (x range, y range, top z), inset a little
DESK_Z = -0.185
DETAIL_GAIN = 1.5                                 # strength of the filmed skin detail (gamma on the ratio)
VEINS = 0.0                                        # the Voronoi vein net read as a pattern; off
WRIST_LIFT = 0.08                                 # wrist floats 8 mm over the desk: flatter hand, flatter index
REACH_FWD = 0.0                                  # hand sits 14 mm further forward than the relaxed index needs (thumb over the button)
YAW0 = float(os.environ.get("HAND_YAW", 30))          # fingers turned this far left of straight ahead (the owner: ~30)
SKIN_DETAIL = os.path.join(base_dir, 'tex/hand-skin-detail.png')   # the owner's own skin (hand_skin.py); optional
SKIN_SRGB = (222, 178, 142)                       # light wheat (hinti) skin, the owner's tone

BASE = {  # the owner's own touchpad pose, measured from their phone video (hand_fit.py, median over 790 frames):
    # index hooked and tapping with the fingertip, the other fingers fanned out a little and arched,
    # knuckles less bent toward the little finger, the thumb almost straight
    'index.1': (-38, 6), 'index.2': (-29,), 'index.3': (-35,),
    'middle.1': (-22, 3), 'middle.2': (-30,), 'middle.3': (-14,),
    'ring.1': (-8, 1), 'ring.2': (-26,), 'ring.3': (-28,),
    'pinky.1': (3, -3), 'pinky.2': (-30,), 'pinky.3': (-38,),
    'thumb.1': (9, 21), 'thumb.2': (-4,), 'thumb.3': (-7,),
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
    """Dry, matte skin: a broad soft specular (no oily sheen), strong tonal variation like real
    skin (warmer, redder knuckles and fingertips, lighter palm, darker creases, blotches, faint
    veins), pores and fine skin lines breaking up the highlight."""
    m = bpy.data.materials.new('Hand skin')
    nt = m.node_tree; L = nt.links
    bsdf = nt.nodes['Principled BSDF']
    rest = attr_node(nt, 'rest', (-2000, 0), 'Vector')
    dorsal = attr_node(nt, 'dorsal', (-2000, -200))
    jt = attr_node(nt, 'joint_t', (-2000, -400))
    jk = attr_node(nt, 'joint_k', (-2000, -600))
    bed = attr_node(nt, 'nailbed', (-2000, -800))
    tipn = attr_node(nt, 'tipness', (-2000, -1000))
    def rgb(c):
        return (lin(c[0]), lin(c[1]), lin(c[2]), 1)
    base = rgb(SKIN_SRGB)
    def clamp01(x, loc):
        return math_node(nt, 'MAXIMUM', math_node(nt, 'MINIMUM', x, 1.0, loc), 0.0, (loc[0]+120, loc[1]))
    def madd(x, a, b, loc):
        o = math_node(nt, 'MULTIPLY_ADD', x, a, loc); o.node.inputs[2].default_value = b
        return o
    def gauss(x, w, loc):
        g = math_node(nt, 'DIVIDE', x, w, loc); g = math_node(nt, 'MULTIPLY', g, g, (loc[0]+120, loc[1]))
        g = math_node(nt, 'MULTIPLY', g, -1.0, (loc[0]+240, loc[1]))
        return math_node(nt, 'EXPONENT', g, None, (loc[0]+360, loc[1]))
    # blotches: large soft patches of warmer/cooler and lighter/darker skin
    n1 = node(nt, 'ShaderNodeTexNoise', (-1700, 400), Scale=3.5, Detail=3.0, Roughness=0.5)
    n2 = node(nt, 'ShaderNodeTexNoise', (-1700, 200), Scale=14.0, Detail=4.0, Roughness=0.6)
    n3 = node(nt, 'ShaderNodeTexNoise', (-1700, 0), Scale=90.0, Detail=2.0, Roughness=0.5)
    for n_ in (n1, n2, n3):
        L.new(rest, n_.inputs['Vector'])
    col = mix_rgb(nt, n1.outputs['Fac'], (base[0]*0.88, base[1]*0.86, base[2]*0.88, 1), (base[0]*1.08, base[1]*1.02, base[2]*0.96, 1), (-1400, 300))
    # n2: slightly redder patches
    col = mix_rgb(nt, math_node(nt, 'MULTIPLY', n2.outputs['Fac'], 0.5, (-1400, 150)), col, rgb((222, 168, 142)), (-1250, 300))
    col = mix_rgb(nt, math_node(nt, 'MULTIPLY', n3.outputs['Fac'], 0.6, (-1250, 100)), col, (base[0]*0.9, base[1]*0.84, base[2]*0.8, 1), (-1100, 300))
    # palm and palm-side of the fingers: lighter, pinker
    palmf = clamp01(madd(dorsal, -2.2, -0.35, (-1700, -260)), (-1550, -260))
    col = mix_rgb(nt, palmf, col, rgb((238, 200, 182)), (-950, 300))
    # back of the fingers: knuckle skin darker and redder, with creases
    dors = clamp01(madd(dorsal, 2.5, -0.4, (-1700, -330)), (-1550, -330))
    jk_on = math_node(nt, 'GREATER_THAN', jk, 0.5, (-1700, -600))
    knk = math_node(nt, 'MULTIPLY', math_node(nt, 'MULTIPLY', gauss(jt, 0.08, (-1700, -450)), dors, (-1200, -450)), jk_on, (-1050, -450))
    col = mix_rgb(nt, math_node(nt, 'MULTIPLY', knk, 0.75, (-900, -450)), col, rgb((204, 146, 124)), (-800, 300))
    # fingertips and around the nails flushed
    col = mix_rgb(nt, math_node(nt, 'MULTIPLY', tipn, 0.55, (-900, -1000)), col, rgb((232, 160, 142)), (-650, 300))
    col = mix_rgb(nt, bed, col, rgb((232, 158, 150)), (-500, 300))
    # faint veins on the back of the hand (cell edges of a coarse Voronoi, masked)
    vor = node(nt, 'ShaderNodeTexVoronoi', (-1700, -1250), Scale=5.0, Randomness=1.0)
    vor.feature = 'DISTANCE_TO_EDGE'
    L.new(rest, vor.inputs['Vector'])
    vein = math_node(nt, 'SUBTRACT', 1.0, math_node(nt, 'DIVIDE', vor.outputs['Distance'], 0.035, (-1500, -1250)), (-1350, -1250))
    vein = clamp01(vein, (-1200, -1250))
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); sep.location = (-1850, -1450); L.new(rest, sep.inputs[0])
    # wrist (y ~ -0.2) to just before the knuckles (y ~ 0.8)
    yband = math_node(nt, 'MULTIPLY', clamp01(madd(sep.outputs['Y'], 3.0, 0.6, (-1700, -1450)), (-1550, -1450)),
                      clamp01(madd(sep.outputs['Y'], -4.0, 3.2, (-1700, -1550)), (-1550, -1550)), (-1350, -1500))
    veinm = math_node(nt, 'MULTIPLY', math_node(nt, 'MULTIPLY', vein, yband, (-1050, -1300)), dors, (-900, -1300))
    col = mix_rgb(nt, math_node(nt, 'MULTIPLY', veinm, VEINS*0.22, (-750, -1300)), col, rgb((176, 160, 170)), (-350, 300))
    # the owner's own skin detail, baked from their phone video into the hand's UVs (hair, pores, knuckle
    # wrinkles, tendons, small veins and the local colour changes, around 1.0): it replaces the procedural
    # blotches' fine part and drives a little of the relief
    det_lum = None
    if os.path.exists(SKIN_DETAIL):
        im = bpy.data.images.load(SKIN_DETAIL, check_existing=True)
        im.colorspace_settings.name = 'Non-Color'
        uvn = nt.nodes.new('ShaderNodeUVMap'); uvn.uv_map = 'UVMap'; uvn.location = (-1000, 700)
        tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = im; tx.location = (-800, 700); tx.interpolation = 'Cubic'
        L.new(uvn.outputs['UV'], tx.inputs['Vector'])
        two = mix_rgb(nt, 1.0, tx.outputs['Color'], (2.0, 2.0, 2.0, 1), (-550, 650), 'MULTIPLY')
        gam = nt.nodes.new('ShaderNodeGamma'); gam.location = (-400, 650); gam.inputs['Gamma'].default_value = DETAIL_GAIN
        L.new(two, gam.inputs['Color'])
        col = mix_rgb(nt, 1.0, col, gam.outputs['Color'], (-250, 400), 'MULTIPLY')
        bw = nt.nodes.new('ShaderNodeRGBToBW'); bw.location = (-400, 550); L.new(two, bw.inputs['Color'])
        det_lum = bw.outputs['Val']
    L.new(col, bsdf.inputs['Base Color'])
    # dry skin: rough, low specular, no sheen or coat
    bsdf.subsurface_method = 'RANDOM_WALK_SKIN'
    bsdf.inputs['Subsurface Weight'].default_value = 1.0
    bsdf.inputs['Subsurface Radius'].default_value = (1.0, 0.4, 0.22)
    bsdf.inputs['Subsurface Scale'].default_value = 0.02
    bsdf.inputs['Specular IOR Level'].default_value = 0.32
    bsdf.inputs['Sheen Weight'].default_value = 0.0
    bsdf.inputs['Coat Weight'].default_value = 0.0
    rough = madd(n3.outputs['Fac'], 0.14, 0.55, (-500, -100))
    rough = math_node(nt, 'ADD', rough, math_node(nt, 'MULTIPLY', knk, 0.08, (-650, -150)), (-350, -100))
    rough = math_node(nt, 'SUBTRACT', rough, math_node(nt, 'MULTIPLY', tipn, 0.06, (-650, -200)), (-200, -100))
    L.new(rough, bsdf.inputs['Roughness'])
    # micro relief
    pv = node(nt, 'ShaderNodeTexVoronoi', (-1700, -1700), Scale=330.0, Randomness=1.0)
    L.new(rest, pv.inputs['Vector'])
    pores = math_node(nt, 'POWER', pv.outputs['Distance'], 0.5, (-1500, -1700))
    w1 = node(nt, 'ShaderNodeTexWave', (-1700, -1900), Scale=95.0, Distortion=6.0, Detail=3.0)
    w1.bands_direction = 'DIAGONAL'; L.new(rest, w1.inputs['Vector'])
    w2 = node(nt, 'ShaderNodeTexWave', (-1700, -2100), Scale=110.0, Distortion=5.0, Detail=3.0)
    w2.bands_direction = 'Z'; L.new(rest, w2.inputs['Vector'])
    hatch = math_node(nt, 'MINIMUM', w1.outputs['Fac'], w2.outputs['Fac'], (-1500, -2000))
    nz = node(nt, 'ShaderNodeTexNoise', (-1700, -2300), Scale=40.0, Detail=2.0)
    L.new(rest, nz.inputs['Vector'])
    jd = math_node(nt, 'ADD', jt, math_node(nt, 'MULTIPLY', nz.outputs['Fac'], 0.012, (-1500, -2300)), (-1350, -2250))
    lines = math_node(nt, 'COSINE', math_node(nt, 'MULTIPLY', jd, 2*math.pi/0.016, (-1200, -2250)), None, (-1050, -2250))
    lines = math_node(nt, 'MULTIPLY', lines, knk, (-900, -2250))
    deep = math_node(nt, 'MULTIPLY', gauss(jd, 0.006, (-1200, -2450)), math_node(nt, 'MULTIPLY', palmf, jk_on, (-1000, -2550)), (-700, -2450))
    h = math_node(nt, 'MULTIPLY', pores, 0.5, (-1300, -1800))
    h = math_node(nt, 'ADD', h, math_node(nt, 'MULTIPLY', hatch, 0.4, (-1300, -1950)), (-1100, -1800))
    h = math_node(nt, 'ADD', h, math_node(nt, 'MULTIPLY', lines, 0.35, (-800, -2250)), (-900, -1800))
    h = math_node(nt, 'SUBTRACT', h, math_node(nt, 'MULTIPLY', deep, 1.2, (-550, -2450)), (-700, -1800))
    h = math_node(nt, 'ADD', h, math_node(nt, 'MULTIPLY', veinm, VEINS*2.0, (-750, -1400)), (-500, -1800))
    if det_lum is not None:       # dark hair and creases in the filmed skin sit a little lower
        h = math_node(nt, 'ADD', h, math_node(nt, 'MULTIPLY', det_lum, 0.8, (-650, -1650)), (-450, -1700))
    bump = node(nt, 'ShaderNodeBump', (-300, -1500), Strength=0.3, Distance=0.0015)
    L.new(h, bump.inputs['Height'])
    L.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return m

def add_hair(hand_ob):
    """fine dark hair on the back of the wrist, hand and the first finger segments, lying flat toward
    the fingers and the little-finger side; follows the skin through the armature"""
    mod = hand_ob.modifiers.new('Hair', 'PARTICLE_SYSTEM')
    i_arm = list(hand_ob.modifiers).index(hand_ob.modifiers['Armature'])
    hand_ob.modifiers.move(len(hand_ob.modifiers)-1, i_arm+1)
    ps = mod.particle_system
    ps.vertex_group_density = 'hair density'
    ps.vertex_group_length = 'hair density'
    ps.seed = 5
    st = ps.settings
    st.type = 'HAIR'; st.count = int(os.environ.get('HAND_HAIRS', 0 if os.path.exists(SKIN_DETAIL) else 1500))
    st.hair_length = 0.06
    st.emit_from = 'FACE'; st.use_even_distribution = False; st.distribution = 'RAND'
    st.hair_step = 6
    st.use_advanced_hair = True
    # lying almost flat toward the fingers and the little-finger side, each hair a little different
    st.normal_factor = 0.01
    st.object_align_factor = (0.01, 0.03, 0.0)
    st.factor_random = 0.022
    st.brownian_factor = 0.006
    st.use_hair_bspline = True
    st.length_random = 0.65
    # follicles in small groups of 1-3, hairs gently curved
    st.child_type = 'SIMPLE'
    st.child_percent = 2; st.rendered_child_count = 2
    st.child_radius = 0.012; st.child_roundness = 0.6
    st.child_length = 0.85; st.child_length_threshold = 0.3
    st.clump_factor = 0.15
    st.kink = 'WAVE'; st.kink_amplitude = 0.004; st.kink_frequency = 1.3; st.kink_shape = 0.2
    st.roughness_1 = 0.004; st.roughness_endpoint = 0.003
    st.root_radius = 1.0; st.tip_radius = 0.05; st.radius_scale = 0.00024
    st.shape = -0.3
    st.display_step = 3; st.render_step = 4
    hm = bpy.data.materials.new('Arm hair')
    nt = hm.node_tree
    for n_ in list(nt.nodes):
        if n_.type == 'BSDF_PRINCIPLED':
            nt.nodes.remove(n_)
    hb = nt.nodes.new('ShaderNodeBsdfHairPrincipled')
    hb.parametrization = 'MELANIN'
    hb.inputs['Melanin'].default_value = 0.6
    hb.inputs['Melanin Redness'].default_value = 0.28
    hb.inputs['Random Color'].default_value = 0.25
    hb.inputs['Roughness'].default_value = 0.42
    hb.inputs['Random Roughness'].default_value = 0.3
    hb.inputs['Radial Roughness'].default_value = 0.4
    nt.links.new(hb.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    hand_ob.data.materials.append(hm)
    st.material = len(hand_ob.data.materials)
    return mod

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
    bsdf.inputs['Roughness'].default_value = 0.38
    bsdf.inputs['Coat Weight'].default_value = 0.12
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
def desk_floor_group():
    g = bpy.data.node_groups.get('Desk floor')
    if g:
        return g
    g = bpy.data.node_groups.new('Desk floor', 'GeometryNodeTree')
    g.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    g.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nd = g.nodes; L = g.links
    gi = nd.new('NodeGroupInput'); go = nd.new('NodeGroupOutput')
    pos = nd.new('GeometryNodeInputPosition')
    sep = nd.new('ShaderNodeSeparateXYZ'); L.new(pos.outputs[0], sep.inputs[0])
    mx = nd.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'; mx.inputs[1].default_value = DESK_Z+0.003
    L.new(sep.outputs['Z'], mx.inputs[0])
    com = nd.new('ShaderNodeCombineXYZ')
    L.new(sep.outputs['X'], com.inputs[0]); L.new(sep.outputs['Y'], com.inputs[1]); L.new(mx.outputs[0], com.inputs[2])
    sp = nd.new('GeometryNodeSetPosition')
    L.new(gi.outputs[0], sp.inputs['Geometry']); L.new(com.outputs[0], sp.inputs['Position'])
    L.new(sp.outputs[0], go.inputs[0])
    return g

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
        ease_ = 0.05+0.045*min(1, t/0.8)        # sweater ease over the skin
        incuff = t < 0.55
        if incuff:
            ease_ = 0.018+0.01*(t/0.55)
        for j in range(nring):
            th = 2*math.pi*j/nring
            # folds: bunched rings above the cuff, fading up the forearm
            f = 0.0
            if 0.45 < t < 2.6:
                # compression folds: irregular rings that wander around the arm, strongest a hand's
                # width above the cuff; plus a couple of long diagonal drag folds
                amp = 0.034*math.sin(math.pi*(t-0.45)/2.15)**0.7
                for k in range(5):
                    f += amp/(1+0.35*k)*math.sin(t*2*math.pi/(0.17+0.06*k)+fold_ph[k, 0]+1.3*math.sin(th*(1+k % 3)+fold_ph[k, 1]))*(0.55+0.45*math.cos(th-fold_ph[k, 2]))
                f = max(f, -0.016)
            f += 0.012*math.sin(3*th+t*2.4+fold_ph[6, 0])*min(1, t/0.6)*(1 if t < length-0.3 else 0)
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
    # the sleeve lies on the desk: nothing goes below the desk top, so the underside flattens there
    gm = ob.modifiers.new('Rests on the desk', 'NODES'); gm.node_group = desk_floor_group()
    sub = ob.modifiers.new('Subdivision', 'SUBSURF'); sub.levels = 1; sub.render_levels = 2
    return ob

# ---------------------------------------------------------------- kinematics
def box_depth(p):
    """how deep a point is inside the laptop body or the desk (0 when outside)"""
    if abs(p.x) < 1.79 and -1.18 < p.y < 1.18 and -0.15 < p.z < 0.002:
        return min(0.002-p.z, p.y+1.18)
    return max(0.0, DESK_Z-p.z)

def surface_z(x, y):
    """top of whatever is under (x, y): keyboard, laptop deck, or desk"""
    if abs(x) < 1.79 and -1.18 < y < 1.18:
        return 0.025 if y > -0.38 else 0.002
    return DESK_Z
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
    P = np.stack([PAD_C.x+pos[:, 0], PAD_C.y+FINGER_Y+pos[:, 1], np.full(n, PAD_C.z)], 1)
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
    def bone_verts(bone, k=48):
        b = arm.data.bones[bone]; inv = b.matrix_local.inverted(); g = hand_ob.vertex_groups[bone].index
        vs = [inv @ v.co for v in hand_ob.data.vertices if any(x.group == g and x.weight > 0.5 for x in v.groups)]
        step = max(1, len(vs)//k)
        return vs[::step]
    skin_pts = {b: bone_verts(b) for b in ('index.2', 'index.3', 'thumb.2', 'thumb.3')}
    def clearance(hand_M, a, bones):
        worst = 9.0
        for b in bones:
            M = fk(arm, hand_M, a, b)
            for v in skin_pts[b]:
                p = M @ v
                worst = min(worst, p.z-surface_z(p.x, p.y))
        return worst
    def laptop_depth(hand_M, a, bones):
        """how far skin points of these bones are inside the laptop body (0 if none)"""
        d = 0.0
        for b in bones:
            M = fk(arm, hand_M, a, b)
            for v in skin_pts[b]:
                p = M @ v
                if abs(p.x) < 1.79 and -1.18 < p.y < 1.18 and -0.15 < p.z < 0.0:
                    d = max(d, min(-p.z, p.y+1.18))
        return d
    def lowest(hand_M, a, bone):
        """skin point of the bone (its rest-local coords) that is lowest in this pose, and its height"""
        M = fk(arm, hand_M, a, bone)
        best = min(skin_pts[bone], key=lambda v: (M @ v).z)
        return best, (M @ best).z
    probes = {fn: [(f'{fn}.3', contact_local(arm, hand_ob, f'{fn}.3', a)) for a in (0.45, 0.85)] +
                  [(f'{fn}.2', contact_local(arm, hand_ob, f'{fn}.2', 0.5))] for fn in ('middle', 'ring', 'pinky')}
    L_f = FOREARM_LEN*HAND_SCALE; L_u = UPPERARM_LEN*HAND_SCALE
    w_rest = _s(WRIST)
    last_imiss = [(0.0, 0.0)]
    prev_pr = [(math.radians(20), 0.0)]
    P_hand = np.array([v.co for v in hand_ob.data.vertices])
    gh = hand_ob.vertex_groups['hand'].index
    palm_pts = [hand_ob.data.vertices[i].co.copy() for i in range(len(P_hand))
                if any(x.group == gh and x.weight > 0.5 for x in hand_ob.data.vertices[i].groups)
                and hand_ob.data.vertices[i].normal.z < 0.2]
    def solve_frame(f, shift, prev_ix, prev_th):
        H = Vector(Href[f])+Vector((shift[0], shift[1], 0))
        dx_cm = (H.x-PAD_C.x)*10
        yaw = math.radians(YAW0-1.6*dx_cm+1.2*drift[f, 0])
        roll_d = math.radians(1.5*drift[f, 1])
        def hand_matrix(pitch, roll):
            # rigid move G of the rest hand: base-pose index contact -> H, then yaw/pitch/roll about it
            R = (Matrix.Rotation(yaw, 4, 'Z') @ Matrix.Rotation(pitch, 4, 'X') @ Matrix.Rotation(roll+roll_d, 4, 'Y'))
            return Matrix.Translation(H+Vector((drift[f, 2], drift[f, 3], 0))*0.004) @ R @ Matrix.Translation(-c_rest+Vector((0, REACH_FWD, 0)))
        # pitch and roll of the hand, the way the owner holds it: with the thumb in its relaxed (filmed) pose
        # its tip hangs against the laptop's front face; the wrist stays above the desk (or the deck if
        # over the laptop) and the palm out of the laptop
        Ttr = Vector((0, -1.205, -0.07))
        def place_res(x):
            Gm = hand_matrix(x[0], x[1])
            tt = Gm @ (fk(arm, hand_rest, BASE, 'thumb.3') @ ct)
            pwb = Gm @ wb
            floor = DESK_Z if pwb.y < -1.18 else 0.0
            pd = max(box_depth(Gm @ v) for v in palm_pts[::3])
            return np.array([tt.y-Ttr.y, tt.z-Ttr.z, 4*max(0.0, floor+WRIST_LIFT-pwb.z), 6*pd,
                             0.15*(x[0]-prev_pr[0][0]), 0.15*(x[1]-prev_pr[0][1])])
        x = np.array(prev_pr[0], float)
        for _ in range(10):
            r = place_res(x)
            J = np.zeros((len(r), 2))
            for k in range(2):
                dx = x.copy(); dx[k] += 0.01
                J[:, k] = (place_res(dx)-r)/0.01
            x = x-np.linalg.solve(J.T@J+1e-4*np.eye(2), J.T@r)
            x = np.clip(x, [math.radians(-35), math.radians(-60)], [math.radians(45), math.radians(35)])
        prev_pr[0] = tuple(x)
        pitch, roll = x
        G = hand_matrix(pitch, roll)
        hand_M = G @ hand_rest
        # index fingertip on the target (+ lift)
        T = Vector(P[f])+Vector((0, 0, lift[f]))
        def set_index(a, x):
            # x = (knuckle, curl, spread): the curl spreads over all three joints like a relaxed finger
            a['index.1'] = (x[0]+0.3*x[1], x[2]); a['index.2'] = (x[1],); a['index.3'] = (1.15*x[1],)
        ang = dict(BASE)
        # other fingers: small sympathetic movement + slow independent drift
        for k, fn in enumerate(('middle', 'ring', 'pinky')):
            for j in (1, 2, 3):
                b0 = BASE[f'{fn}.{j}']
                ang[f'{fn}.{j}'] = (b0[0]+2.5*drift[f, 4+(k % 2)]*(1 if j < 3 else 0.5),)+tuple(b0[1:])
        ang0 = dict(ang)
        c_loc = ci
        for _ in range(4):           # the lowest point of the fingertip is the one that touches the pad
            ang, prev_ix = solve_chain(arm, hand_M, ang0, set_index, prev_ix, T, 'index.3', c_loc,
                                       reg=[0.002, 0.002, 0.004], lim=np.array([[-55, 20], [-60, -8], [-8, 16]]))
            c_loc, c = lowest(hand_M, ang, 'index.3')
            if c >= T.z-0.0008:
                break
        im = T-point_world(arm, hand_M, ang, 'index.3', c_loc)
        last_imiss[0] = (im.x, im.y)
        # the curled fingers must not go into the laptop: uncurl each just enough that its tip and
        # middle segment rest on (not in) the surface below them
        for fn in ('middle', 'ring', 'pinky'):
            full = {k: ang[k] for k in (f'{fn}.1', f'{fn}.2', f'{fn}.3')}
            def clear(sc_):
                a = dict(ang)
                for k, v in full.items():
                    a[k] = (v[0]*sc_,)+tuple(v[1:])
                worst = 9.0
                for bone, loc in probes[fn]:
                    p = point_world(arm, hand_M, a, bone, loc)
                    worst = min(worst, p.z-surface_z(p.x, p.y))
                return worst, a
            w1, a1 = clear(1.0)
            if w1 < 0.004:
                lo_, hi_ = -0.5, 1.0
                for _ in range(14):
                    mid_ = (lo_+hi_)/2
                    if clear(mid_)[0] >= 0.004:
                        lo_ = mid_
                    else:
                        hi_ = mid_
                ang = clear(lo_)[1]
            elif w1 > 0.006:
                # hovering: curl further until the fingertip rests on the keys / deck, as the owner's do
                lo_, hi_ = 1.0, 2.2
                if clear(hi_)[0] < 0.003:
                    for _ in range(14):
                        mid_ = (lo_+hi_)/2
                        if clear(mid_)[0] >= 0.003:
                            lo_ = mid_
                        else:
                            hi_ = mid_
                ang = clear(lo_)[1]
        # thumb: rests over the left button, presses it on clicks
        base_t = point_world(arm, hand_M, ang, 'thumb.3', ct)
        bx = min(max(base_t.x, BTN[0][0]), BTN[0][1]); by = min(max(base_t.y, BTN[1][0]), BTN[1][1])
        # between clicks the thumb rests relaxed on the laptop's front edge (no strain on the thumb web);
        # around a click it goes onto the left button and the hand moves forward a little to reach it
        Tb = Vector((bx, by, BTN[2]+thumb_h[f]))
        # like the owner's: the thumb hangs down over the laptop's front edge, its pad against the front face
        Tr = Vector((base_t.x, -1.205, -0.07))
        Tt = Tr.lerp(Tb, wpress[f])
        def set_thumb(a, x):
            a['thumb.1'] = (x[0], x[1]); a['thumb.2'] = (x[2],); a['thumb.3'] = (x[2],)
        ang1 = dict(ang)
        t_loc = ct
        for _ in range(4):
            ang, prev_th = solve_chain(arm, hand_M, ang1, set_thumb, prev_th, Tt, 'thumb.3', t_loc,
                                       reg=[0.003, 0.003, 0.003], lim=np.array([[-45, 30], [-40, 40], [-60, 28]]))
            t_loc, c = lowest(hand_M, ang, 'thumb.3')
            dep = laptop_depth(hand_M, ang, ('thumb.2', 'thumb.3'))
            if dep > 0.001:            # touching the front edge: move the thumb out in front of it
                Tt = Tt+Vector((0, -dep-0.002, 0)); continue
            if c >= Tt.z-0.0008:
                break
        ct_used = t_loc
        miss = Tt-point_world(arm, hand_M, ang, 'thumb.3', ct_used)
        if os.environ.get("HAND_DEBUG"): print("CLR", f, round(lowest(hand_M, ang, "index.3")[1]*100, 2), round(T.z*100, 2), np.round(prev_ix, 1), round(math.degrees(pitch), 1), round(math.degrees(roll), 1))
        return G, hand_M, ang, prev_ix, prev_th, miss, pitch, dx_cm

    # thumb on the button around each click (1 within 5 frames of the press, easing out over 12)
    wpress = np.zeros(n)
    for k in path['presses']:
        for f in range(max(0, k-17), min(n, k+18)):
            d = abs(f-k)
            wpress[f] = max(wpress[f], 1.0 if d <= 5 else float(hand_motion.ease(1-(d-5)/12)))
    # pass 1: where the thumb cannot reach the button, the whole hand has to sit further forward;
    # smooth that shift over time
    shift = np.zeros((n, 2))
    for it in range(2):
        need = np.zeros((n, 2))
        pi_, pt_ = np.array([-29, -29, 6.0]), np.array([0, 0, -6.0])
        for f in range(n):
            *_, pi_, pt_, miss, _, _ = solve_frame(f, shift[f], pi_, pt_)
            imiss_ = last_imiss[0]
            need[f] = (miss.x*wpress[f], miss.y*wpress[f])
        shift = shift+lowpass(lowpass(need*1.1, 4.0), 4.0)
    frames = range(n) if frames is None else frames
    log = []
    prev_ix = np.array([-29, -29, 6.0]); prev_th = np.array([0, 0, -6.0])
    for f in frames:
        G, hand_M, ang, prev_ix, prev_th, miss, pitch, dx_cm = solve_frame(f, shift[f], prev_ix, prev_th)
        reach = miss.length
        # forearm: from the wrist back to the elbow on the desk, toward the lower right
        W = G @ w_rest
        E_z = DESK_Z+0.30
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
    add_hair(ob)
    nm = nail_material()
    for n in nails:
        n.data.materials.append(nm)
    sleeve.data.materials.append(knit_material())
    log = animate(arm, ob, sleeve, frames)
    return arm, ob, nails, sleeve, log
