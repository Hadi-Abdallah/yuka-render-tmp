# Builds the right hand that works the Dell trackpad: rigged skin, nails, sweater sleeve.
# exec()'d inside a scene by hand_scene.py (globals: base_dir). Units: 1 = 10 cm, as in the room.
#
# Start: "Hand  - Realistic" from Blender Studio's Human Base Meshes (CC0), multires level 1 applied.
# Hand-local frame (also armature space): fingers +Y, back of the hand +Z, thumb -X, wrist ~origin.
# Every per-vertex field the shaders need (rest position, back-of-hand mask, joint creases, nail
# beds, knuckles) is baked as attributes on the base mesh, so the skin texture sticks to the skin
# while the armature moves it.
import bpy, bmesh, math
import numpy as np
from pathlib import Path
from mathutils import Matrix, Vector, Euler
from mathutils.bvhtree import BVHTree

HAND_SCALE = 0.93                       # 20.5 cm -> 19 cm wrist crease to middle fingertip
HB = Path(base_dir)/'room-assets/human-base-meshes/human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend'
JERSEY = Path(base_dir)/'room-assets/jersey_melange/textures'

# the owner's hand is slimmer than the base mesh: narrower (x) and a little thinner (z), same length
SLIM_X, SLIM_Z, SLIM_XC = 0.90, 0.93, -0.15
SLIM = Matrix.Translation((SLIM_XC, 0, 0)) @ Matrix.Diagonal((SLIM_X, 1, SLIM_Z, 1)) @ Matrix.Translation((-SLIM_XC, 0, 0))

def _s(v):
    return SLIM @ (Vector(v)*HAND_SCALE)

# ---------------------------------------------------------------- joints (unscaled hand-local units)
# read off top/side orthographic views of the base mesh; tips are the mesh extremes.
FINGERS = {
    #          MCP                 tip                  proportions prox/mid/dist(+pulp)
    'index':  ((-0.385, 0.985, -0.035), (-0.560, 1.880, -0.150), (.50, .29, .21)),
    'middle': ((-0.190, 0.990, -0.030), (-0.175, 2.035, -0.165), (.50, .30, .20)),
    'ring':   (( 0.085, 0.950, -0.045), ( 0.118, 1.925, -0.215), (.49, .31, .20)),
    'pinky':  (( 0.330, 0.860, -0.060), ( 0.525, 1.640, -0.210), (.48, .28, .24)),
}
THUMB = ((-0.270, 0.220, -0.120), (-0.555, 0.560, -0.220), (-0.745, 0.845, -0.250), (-0.925, 1.080, -0.255))
WRIST = (-0.050, 0.020, -0.030)
FOREARM_LEN = 2.55                        # elbow to wrist, unscaled (26 cm scaled... ~24 cm)
UPPERARM_LEN = 3.0

def finger_points(name):
    mcp, tip, (a, b, c) = FINGERS[name]
    mcp, tip = Vector(mcp), Vector(tip)
    d = tip-mcp
    pip = mcp+d*a
    dip = pip+d*b
    return [mcp, pip, dip, tip]

def collection_for(name):
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    return col

# ---------------------------------------------------------------- mesh
def load_hand_mesh():
    with bpy.data.libraries.load(str(HB)) as (src, dst):
        dst.objects = ['Hand  - Realistic']
    src_ob = dst.objects[0]
    bpy.context.scene.collection.objects.link(src_ob)
    for m in src_ob.modifiers:
        if m.type == 'MULTIRES':
            m.levels = m.render_levels = 1
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(src_ob.evaluated_get(dg))
    bpy.data.objects.remove(src_ob)
    me.name = 'Trackpad hand skin'
    R = Matrix(((-1, 0, 0), (0, 0, -1), (0, -1, 0))).to_4x4()
    me.transform(SLIM @ Matrix.Scale(10*HAND_SCALE, 4) @ R)
    for p in me.polygons:
        p.use_smooth = True
    return me

def seg_dist(P, a, b):
    """distance of points P (n,3) to segment ab, and the parameter along it (unclamped, in length units)"""
    a, b = np.array(a), np.array(b)
    d = b-a; L = np.linalg.norm(d); u = d/L
    t = (P-a)@u
    q = a+np.clip(t, 0, L)[:, None]*u
    return np.linalg.norm(P-q, axis=1), t, L

def smooth(x, lo, hi):
    t = np.clip((x-lo)/(hi-lo), 0, 1)
    return t*t*(3-2*t)

def refine_joints(me):
    """The hand-read joints sit near the outline of each finger; move them onto the bone axis:
    centre of a ring of rays cast from inside the finger, perpendicular to it. Knuckles (MCP)
    go to mid-thickness of the hand, a little toward the back like the metacarpal heads."""
    bm = bmesh.new(); bm.from_mesh(me)
    bvh = BVHTree.FromBMesh(bm)
    def centre(c, ax, r=0.13):
        for _ in range(3):
            s0 = ax.orthogonal().normalized(); s1 = ax.cross(s0)
            hits = []
            for k in range(24):
                a = 2*math.pi*k/24
                d = s0*math.cos(a)+s1*math.sin(a)
                h = bvh.ray_cast(c, d, r)[0]
                if h is not None:
                    hits.append(h)
            if len(hits) < 18:
                break
            n = Vector((0, 0, 0))
            for h in hits:
                n += h
            n /= len(hits)
            c = c+(n-c-ax*(n-c).dot(ax))
        return c
    def mid_z(c, f=0.5):
        top = bvh.ray_cast(Vector((c.x, c.y, 2)), Vector((0, 0, -1)), 4)[0]
        bot = bvh.ray_cast(Vector((c.x, c.y, -2)), Vector((0, 0, 1)), 4)[0]
        if top is None or bot is None:
            return c
        return Vector((c.x, c.y, bot.z+f*(top.z-bot.z)))
    joints = {}
    for f in FINGERS:
        pts = [_s(p) for p in finger_points(f)]
        ax = (pts[3]-pts[0]).normalized()
        # the side-view read put the finger joints too low: start each from the vertical middle
        new = [mid_z(pts[0], 0.55)]
        for k in (1, 2):
            new.append(centre(mid_z(pts[k]), ax))
        probe = pts[3]-ax*0.07
        new.append(pts[3]+(centre(mid_z(probe), ax)-probe))
        joints[f] = new
    tp = [_s(p) for p in THUMB]
    new = [tp[0]]
    for k in (1, 2):
        ax = (tp[k+1]-tp[k-1]).normalized()
        new.append(centre(mid_z(tp[k]), ax))
    ax = (tp[3]-tp[2]).normalized()
    probe = tp[3]-ax*0.07
    new.append(tp[3]+(centre(mid_z(probe), ax)-probe))
    joints['thumb'] = new
    bm.free()
    return joints

def fill_out(me, joints, finger_gain=0.0, thumb_gain=0.0, soften=6):
    """The base mesh is a lean, bony hand: fingers a little fuller (radially from the bone axis),
    the tendon and vein relief on the back of the hand softened (Laplacian smoothing, masked)."""
    P = np.array([v.co for v in me.vertices])
    D = []
    for f in FINGERS:
        pts = [np.array(p) for p in joints[f]]
        D.append(seg_dist(P, pts[0], pts[3])[0])
    D = np.stack(D, 1); near = D.argmin(1)
    out = P.copy()
    for i, f in enumerate(FINGERS):
        pts = [np.array(p) for p in joints[f]]
        d, t, L = seg_dist(P, pts[0], pts[3])
        u = (pts[3]-pts[0])/L
        q = pts[0]+np.clip(t, 0, L)[:, None]*u
        m = (near == i)*smooth(t, 0.02, 0.15)*(1-smooth(d, 0.12, 0.2))
        out += (P-q)*(finger_gain*m)[:, None]
    tp = [np.array(p) for p in joints['thumb']]
    d, t, L = seg_dist(P, tp[1], tp[3])
    u = (tp[3]-tp[1])/L; q = tp[1]+np.clip(t, 0, L)[:, None]*u
    m = smooth(t, 0.0, 0.1)*(1-smooth(d, 0.11, 0.17))*(D.min(1) > d)
    out += (P-q)*(thumb_gain*m)[:, None]
    # soften the back of the hand between wrist and knuckles
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    nbr = [[e.other_vert(v).index for e in v.link_edges] for v in bm.verts]
    N = np.array([v.normal for v in bm.verts]); bm.free()
    w = _s(WRIST)
    mask = smooth(N[:, 2], 0.2, 0.6)*smooth(P[:, 1], w.y+0.05, w.y+0.25)*(1-smooth(P[:, 1], 0.80, 0.95))
    for k in range(2*soften):                      # Taubin smoothing: no shrinking
        avg = np.array([out[n].mean(0) if n else out[i] for i, n in enumerate(nbr)])
        out += (avg-out)*((0.5 if k % 2 == 0 else -0.53)*mask)[:, None]
    me.vertices.foreach_set('co', out.astype(np.float32).ravel())
    me.update()

# ---------------------------------------------------------------- build
def build_hand(name='Trackpad hand'):
    col = collection_for(name)
    me = load_hand_mesh()
    joints = refine_joints(me)
    fill_out(me, joints)
    P = np.array([v.co for v in me.vertices])
    nv = len(P)

    # --- armature (rest = flat hand in hand-local space; the armature object stays at identity)
    arm_data = bpy.data.armatures.new(name+' rig')
    arm = bpy.data.objects.new(name+' rig', arm_data)
    col.objects.link(arm)
    arm.show_in_front = True
    bpy.context.view_layer.objects.active = arm
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_data.edit_bones
    up = Vector((0, 0, 1))
    w = _s(WRIST)
    b = eb.new('forearm'); b.head = w+Vector((0, -FOREARM_LEN*HAND_SCALE, 0)); b.tail = w; b.align_roll(up)
    b = eb.new('upperarm'); b.head = w+Vector((0, -(FOREARM_LEN+UPPERARM_LEN)*HAND_SCALE, 0)); b.tail = w+Vector((0, -FOREARM_LEN*HAND_SCALE, 0)); b.align_roll(up)
    hand = eb.new('hand'); hand.head = w; hand.tail = _s(FINGERS['middle'][0]); hand.align_roll(up)
    for f in FINGERS:
        pts = joints[f]
        parent = hand
        for k in range(3):
            b = eb.new(f'{f}.{k+1}'); b.head = pts[k]; b.tail = pts[k+1]; b.align_roll(up)
            b.parent = parent; b.use_connect = k > 0
            parent = b
    tp = joints['thumb']
    thumb_up = Vector((-0.75, 0.15, 0.65)).normalized()   # thumbnail faces out and up
    parent = hand
    for k in range(3):
        b = eb.new(f'thumb.{k+1}'); b.head = tp[k]; b.tail = tp[k+1]; b.align_roll(thumb_up)
        b.parent = parent; b.use_connect = k > 0
        parent = b
    bpy.ops.object.mode_set(mode='OBJECT')

    # --- weights
    W = {}
    fingers_np = {f: [np.array(p) for p in joints[f]] for f in joints}
    # which finger a vertex belongs to (only meaningful distal of the knuckles)
    dists = {}
    for f in FINGERS:
        pts = fingers_np[f]
        d, t, L = seg_dist(P, pts[0], pts[3])
        dists[f] = (d, t, L)
    names = list(FINGERS)
    D = np.stack([dists[f][0] for f in names], 1)
    near = np.argmin(D, 1)
    # thumb membership: nearer the thumb chain than the index metacarpal
    tpn = fingers_np['thumb']
    dth = np.min(np.stack([seg_dist(P, tpn[k], tpn[k+1])[0] for k in range(3)], 1), 1)
    dmeta = seg_dist(P, np.array(_s(WRIST)), fingers_np['index'][0])[0]
    # wide, soft border so the web between thumb and index stretches instead of folding
    thumb_w = smooth(np.minimum(dmeta, D.min(1))-dth, -0.06, 0.16)*smooth(seg_dist(P, tpn[0], tpn[3])[1], -0.10, 0.30)
    for f_i, f in enumerate(names):
        pts = fingers_np[f]
        d, t, L = dists[f]
        mine = (near == f_i).astype(float)*(1-thumb_w)
        tp_ = np.linalg.norm(pts[1]-pts[0]); td = tp_+np.linalg.norm(pts[2]-pts[1])
        bw = .045*HAND_SCALE
        w1 = smooth(t, -0.11*HAND_SCALE, 0.05*HAND_SCALE)*(1-smooth(t, tp_-bw, tp_+bw))
        w2 = smooth(t, tp_-bw, tp_+bw)*(1-smooth(t, td-bw, td+bw))
        w3 = smooth(t, td-bw, td+bw)
        reach = 1-smooth(d, 0.17*HAND_SCALE, 0.26*HAND_SCALE)        # fade out across the palm
        W[f+'.1'] = w1*mine*reach; W[f+'.2'] = w2*mine*reach; W[f+'.3'] = w3*mine*reach
    # thumb chain
    t_all = []
    acc = 0
    seg_len = [np.linalg.norm(tpn[k+1]-tpn[k]) for k in range(3)]
    d0, t0, L0 = seg_dist(P, tpn[0], tpn[1]); d1, t1, _ = seg_dist(P, tpn[1], tpn[2]); d2, t2, _ = seg_dist(P, tpn[2], tpn[3])
    bw = .085*HAND_SCALE
    # parameter along the whole chain via the nearest segment
    tt = np.where((d0 <= d1) & (d0 <= d2), t0, np.where(d1 <= d2, seg_len[0]+t1, seg_len[0]+seg_len[1]+t2))
    c1, c2 = seg_len[0], seg_len[0]+seg_len[1]
    W['thumb.1'] = thumb_w*smooth(tt, 0.02, 0.16*HAND_SCALE)*(1-smooth(tt, c1-bw, c1+bw))
    W['thumb.2'] = thumb_w*smooth(tt, c1-bw, c1+bw)*(1-smooth(tt, c2-bw, c2+bw))
    W['thumb.3'] = thumb_w*smooth(tt, c2-bw, c2+bw)
    # forearm / hand split at the wrist (along hand-local Y)
    wy = _s(WRIST).y
    fore = 1-smooth(P[:, 1], wy-0.14*HAND_SCALE, wy+0.06*HAND_SCALE)
    used = sum(W.values())
    used = np.clip(used, 0, 1)
    for k in W:
        W[k] = W[k]*(1-fore)
    W['hand'] = np.clip(1-used, 0, 1)*(1-fore)
    W['forearm'] = fore
    tot = sum(W.values())
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    for k, v in W.items():
        vg = ob.vertex_groups.new(name=k)
        for i in np.nonzero(v > 1e-4)[0]:
            vg.add([int(i)], float(v[i]/tot[i]), 'REPLACE')

    # --- baked fields for the skin shader
    def attr(nm, vals, kind='FLOAT'):
        a = me.attributes.new(nm, kind, 'POINT')
        if kind == 'FLOAT':
            a.data.foreach_set('value', np.asarray(vals, np.float32).ravel())
        else:
            a.data.foreach_set('vector', np.asarray(vals, np.float32).ravel())
    attr('rest', P, 'FLOAT_VECTOR')
    me.calc_loop_triangles() if hasattr(me, 'calc_loop_triangles') else None
    N = np.array([v.normal for v in me.vertices])
    attr('dorsal', N[:, 2])
    # joints: signed distance to the nearest finger/thumb joint along that finger, and across it
    jt = np.full(nv, 9.0); jw = np.zeros(nv); jk = np.zeros(nv)   # jk: 1 MCP, 2 PIP, 3 DIP
    for f in list(FINGERS)+['thumb']:
        pts = fingers_np[f]
        ax = pts[-1]-pts[0]; ax /= np.linalg.norm(ax)
        side = np.cross(ax, [0, 0, 1.0]); side /= np.linalg.norm(side)
        d_f = seg_dist(P, pts[0], pts[3])[0]
        for k, j in enumerate(pts[:3]):
            tj = (P-j)@ax
            sel = (np.abs(tj) < np.abs(jt)) & (d_f < 0.16*HAND_SCALE) & (np.abs(tj) < 0.12)
            jt[sel] = tj[sel]; jw[sel] = ((P-j)@side)[sel]; jk[sel] = k+1
    attr('joint_t', jt); attr('joint_w', jw); attr('joint_k', jk)
    # nail bed mask (filled in by build_nails), knuckle pads
    attr('nailbed', np.zeros(nv))
    # fingertip flush (last ~third of the distal phalanx) and where the hair grows
    tip = np.zeros(nv); hair = np.zeros(nv)
    dors = smooth(N[:, 2], 0.15, 0.45)
    for f_i, f in enumerate(names):
        d, t, L = dists[f]
        mine = (near == f_i)*(1-thumb_w)
        tip = np.maximum(tip, mine*smooth(t, 0.80*L, 0.97*L))
        tp_ = np.linalg.norm(fingers_np[f][1]-fingers_np[f][0])
        hair = np.maximum(hair, mine*dors*0.6*smooth(t, 0.04, 0.09)*(1-smooth(t, tp_*0.7, tp_*0.92)))
    tip = np.maximum(tip, thumb_w*smooth(tt, c2+0.10, seg_len[0]+seg_len[1]+seg_len[2]))
    in_hand = (np.max(D, 1) >= 0)*(D.min(1) > 0.10)
    wy_ = _s(WRIST).y
    hand_back = dors*(1-thumb_w*0.6)*smooth(P[:, 1], -0.9, -0.6)*(1-smooth(P[:, 1], 0.70, 0.88))
    # dense on the wrist, sparse over the middle of the back of the hand, a bit more toward the little finger
    hand_back *= np.where(P[:, 1] < wy_, 1.0, 0.3+0.25*smooth(P[:, 0], -0.2, 0.35))
    hair = np.maximum(hair, hand_back*in_hand)
    hair = np.maximum(hair, thumb_w*dors*0.3*smooth(tt, 0.1, 0.2)*(1-smooth(tt, c1, c1+0.05)))
    # patchy, like real body hair
    patch = 0.55+0.45*np.sin(P[:, 0]*23+1.3)*np.sin(P[:, 1]*19+0.4)*np.sin(P[:, 2]*17+2.1+P[:, 0]*7)
    hair *= np.clip(patch, 0.15, 1)
    attr('tipness', tip)
    vg = ob.vertex_groups.new(name='hair density')
    for i in np.nonzero(hair > 0.02)[0]:
        vg.add([int(i)], float(hair[i]), 'REPLACE')
    am = ob.modifiers.new('Armature', 'ARMATURE'); am.object = arm
    am.use_deform_preserve_volume = True                 # dual quaternion: no pinched knuckles/thumb web
    sub = ob.modifiers.new('Subdivision', 'SUBSURF'); sub.levels = 1; sub.render_levels = 2
    sub.quality = 3
    ob['joints'] = {f: [list(p) for p in joints[f]] for f in joints}
    return arm, ob, joints

def place_bone_child(ob, arm, bone):
    """parent ob to a bone keeping its current (rest) world placement"""
    ob.parent = arm; ob.parent_type = 'BONE'; ob.parent_bone = bone
    b = arm.data.bones[bone]
    ob.matrix_parent_inverse = (arm.matrix_world @ b.matrix_local @ Matrix.Translation((0, b.length, 0))).inverted()

def build_nails(arm, hand_ob, joints):
    """Nail plates conforming to the rest skin: raised in the middle, tucked under the folds at the
    sides and cuticle, a free edge of ~1 mm past the fingertip."""
    dg = bpy.context.evaluated_depsgraph_get()
    hand_ob.modifiers['Armature'].show_viewport = False
    sub = hand_ob.modifiers['Subdivision']; lv = sub.levels; sub.levels = 2
    dg.update()
    ev = hand_ob.evaluated_get(dg)
    bm = bmesh.new(); bm.from_mesh(ev.to_mesh()); ev.to_mesh_clear()
    bvh = BVHTree.FromBMesh(bm)
    hand_ob.modifiers['Armature'].show_viewport = True; sub.levels = lv
    nails = []
    dims = {'thumb': (.135, .150), 'index': (.105, .118), 'middle': (.112, .124), 'ring': (.104, .118), 'pinky': (.088, .100)}
    me_attr = hand_ob.data.attributes['nailbed']
    P = np.array([v.co for v in hand_ob.data.vertices]); bed = np.zeros(len(P))
    for f, pts in joints.items():
        dip, tip = Vector(pts[2]), Vector(pts[3])
        ax = (tip-dip).normalized()
        up = Vector((0, 0, 1)) if f != 'thumb' else Vector((-0.75, 0.15, 0.65)).normalized()
        side = ax.cross(up).normalized(); up = side.cross(ax).normalized()
        L, Wd = dims[f]
        L *= HAND_SCALE; Wd *= HAND_SCALE
        # find the dorsal surface point above the tip end: cast down from above along -up
        nu, nv_ = 14, 10
        verts = []; faces = []
        start = (tip-dip).length-L-0.012
        for i in range(nu+1):
            s = i/nu
            for j in range(nv_+1):
                q = j/nv_*2-1
                a = start+s*(L+0.012)
                o = dip+ax*a+side*q*Wd*.5+up*0.6
                hit, nrm, *_ = bvh.ray_cast(o, -up, 1.2)
                over = s*(L+0.012) > L-0.004          # past the fingertip pulp
                if hit is None or over:
                    # free edge: continue the plate in the direction of the last row, curving down
                    prev = verts[-(nv_+1)] if i > 0 else o
                    hit = Vector(prev)+ax*(L+0.012)/nu-up*0.004
                    nrm = up
                    off = 0
                else:
                    edge = abs(q)
                    off = 0.0045*(1-edge**2)+0.0012 - 0.0040*smooth(np.array(edge), .72, 1.0)[()] - 0.0040*(1-smooth(np.array(s), 0, .16)[()])
                verts.append(hit+nrm*off if not over else hit)
            pass
        for i in range(nu):
            for j in range(nv_):
                a = i*(nv_+1)+j
                faces.append((a, a+1, a+nv_+2, a+nv_+1))
        nm = bpy.data.meshes.new(f'Nail {f}')
        nm.from_pydata([tuple(v) for v in verts], [], faces)
        uv = nm.uv_layers.new(name='UVMap')
        for poly in nm.polygons:
            poly.use_smooth = True
            for li in poly.loop_indices:
                vi = nm.loops[li].vertex_index
                uv.data[li].uv = ((vi % (nv_+1))/nv_, (vi//(nv_+1))/nu)
        no = bpy.data.objects.new(f'{hand_ob.name} nail {f}', nm)
        hand_ob.users_collection[0].objects.link(no)
        sol = no.modifiers.new('Plate', 'SOLIDIFY'); sol.thickness = 0.0045; sol.offset = -1
        ss = no.modifiers.new('Subdivision', 'SUBSURF'); ss.levels = 1; ss.render_levels = 2
        place_bone_child(no, arm, f'{f}.3')
        nails.append(no)
        # nail bed mask on the skin: under the plate area
        rel = P-np.array(dip)
        a_ = rel@np.array(ax); q_ = rel@np.array(side); h_ = rel@np.array(up)
        m = smooth(a_, start-0.01, start+0.02)*(1-smooth(np.abs(q_), Wd*.5-0.01, Wd*.5+0.012))*smooth(h_, 0.0, 0.04)*(a_ < (tip-dip).length+0.02)
        bed = np.maximum(bed, m)
    me_attr.data.foreach_set('value', bed.astype(np.float32))
    return nails
