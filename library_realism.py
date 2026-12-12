# The library, lived in. exec()'d by rebuild_tablet_scene.py (globals: bpy, base_dir) before filmed_look.py,
# or: blender -b room-tablet-v2.blend -P library_realism.py (applies and saves).
# Same books, same sets, same shelves and order; only what a real shelf has and a built one does not:
# - books are not flush: each sits a little deeper or shallower, a few are pushed back, a few are skewed;
# - small uneven gaps between volumes; where a row has room, its last volume leans on its neighbour;
# - bindings differ: each volume a touch lighter/darker (age, light), head and tail of the spine worn,
#   the gold foil is metal (it catches the shelf light and moves with the camera), the stamping is pressed in;
# - dust on what faces up: page tops, cover edges, the shelf boards in front of the books.
import bpy, math, random
from mathutils import Vector

SCENE = bpy.context.scene
rng = random.Random(1611)

def _local_box(e):
    """book's extent in its own (unrotated) frame: x min/max, z max"""
    xs, zs = [], []
    for c in e.children:
        for p in c.bound_box:
            q = c.matrix_local @ Vector(p)
            xs.append(q.x); zs.append(q.z)
    return min(xs), max(xs), max(zs)

def arrange():
    books = [o for o in bpy.data.objects if o.type == 'EMPTY' and o.name.split('.')[0] == 'bk']
    rows = {}
    for b in books:
        col = 0 if b.location.x < 7.2 else 1
        rows.setdefault((round(b.location.z, 1), col), []).append(b)
    leaned = 0
    for (z, col), row in sorted(rows.items(), key=lambda kv: (-kv[0][0], kv[0][1])):
        row.sort(key=lambda b: b.location.x)
        right_wall = (7.2 if col == 0 else 13.2)-0.14
        info = []
        for b in row:
            x0, x1, h = _local_box(b)
            info.append([b, x0, x1, h, abs(b.rotation_euler.y) > 0.03])
        # uneven gaps, measured from the row's own start
        upright = [r for r in info if not r[4]]
        lefts = [r[0].location.x+r[1] for r in upright]
        span = upright[-1][0].location.x+upright[-1][2]-lefts[0]
        widths = sum(r[2]-r[1] for r in upright)
        room = right_wall-(lefts[0]+span)
        gaps = [0.0]+[0.004+min(rng.expovariate(1/0.010), 0.05) for _ in upright[1:]]
        # now and then two groups of a set stand a finger apart
        for k in range(2, len(gaps)-1):
            if rng.random() < 0.08:
                gaps[k] += rng.uniform(0.03, 0.07)
        extra = sum(gaps)-(span-widths)
        if extra > room*0.6:
            f = max(0.0, (span-widths+room*0.6)/sum(gaps)); gaps = [g*f for g in gaps]
        x = lefts[0]; shift_last = 0.0
        for r, g in zip(upright, gaps):
            b, x0, x1 = r[0], r[1], r[2]
            x += g
            new_cx = x-x0
            shift_last = new_cx-b.location.x
            b.location.x = new_cx
            x += x1-x0
            # depth: never flush
            dy = max(-0.05, min(0.18, rng.gauss(0.02, 0.055)))
            if rng.random() < 0.12:
                dy = rng.uniform(0.10, 0.24)      # pushed back
            b.location.y += dy
            b.rotation_euler.z += rng.gauss(0, 0.014)
            b.scale.z *= 1+rng.gauss(0, 0.004)
        for r in info:                            # the one already leaning keeps its place on its neighbour
            if r[4]:
                r[0].location.x += shift_last
        # the last volume leans where the row has room (on two rows, the ones the camera sees most)
        if leaned < 2 and not info[-1][4] and len(upright) > 4 and right_wall-x > 0.8 and z > 0:
            b, x0, x1, h, _ = upright[-1]
            nb = upright[-2]; xn = nb[0].location.x+nb[2]
            w = x1-x0; a = rng.uniform(0.10, 0.15)
            b.rotation_euler.y = -a
            b.location.z += w/2*math.sin(a)
            b.location.x = xn+w/2*math.cos(a)+h*math.sin(a)-0.004
            leaned += 1
    # two smaller volumes lying flat in the widest gap (bottom right): every real shelf has a pile somewhere
    key = max(rows, key=lambda k: (7.2 if k[1] == 0 else 13.2)-max(b.location.x for b in rows[k]))
    row = sorted(rows[key], key=lambda b: b.location.x)
    last = row[-1]; lx1 = _local_box(last)[1]
    x = last.location.x+lx1+0.16; zt = row[0].location.z
    src = [sorted(rows[k], key=lambda b: b.location.x)[i] for k, i in (((2.3, 1), 1), ((5.7, 0), 4))]
    for n, sb in enumerate(src):
        e = sb.copy(); SCENE.collection.objects.link(e)
        for c in sb.children:
            cc = c.copy(); cc.parent = e; cc.matrix_parent_inverse = c.matrix_parent_inverse.copy()
            for col in c.users_collection:
                col.objects.link(cc)
        x0, x1, h = _local_box(sb); w = x1-x0; k = 0.86
        e.scale = (k, k, k); e.rotation_euler = (0, math.pi/2, rng.gauss(0, 0.05))
        e.location = (x+n*0.05, sb.location.y-0.15*n+0.05, zt+w*k/2)
        zt += w*k
    print('library_realism: arranged', len(books), 'books in', len(rows), 'rows,', leaned, 'leaning')

def _bsdf(m):
    return next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')

def _lerp_into(nt, inp, value, fac, is_color):
    """input := mix(current, value, fac)"""
    N, L = nt.nodes, nt.links
    if is_color:
        mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; a, b_, o = mx.inputs[6], mx.inputs[7], mx.outputs[2]
    else:
        mx = N.new('ShaderNodeMix'); mx.data_type = 'FLOAT'; a, b_, o = mx.inputs[2], mx.inputs[3], mx.outputs[0]
    if inp.links:
        L.new(inp.links[0].from_socket, a)
    else:
        a.default_value = inp.default_value
    if isinstance(value, bpy.types.NodeSocket):
        L.new(value, b_)
    else:
        b_.default_value = value
    L.new(fac, mx.inputs[0]); L.new(o, inp)
    return mx

def add_dust(m, amount, scale=6.0, col=(0.34, 0.32, 0.29, 1)):
    nt = m.node_tree; N, L = nt.nodes, nt.links; b = _bsdf(m)
    geo = N.new('ShaderNodeNewGeometry'); sep = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['Normal'], sep.inputs[0])
    up = N.new('ShaderNodeMapRange'); up.inputs['From Min'].default_value = 0.80; up.inputs['From Max'].default_value = 0.97
    L.new(sep.outputs['Z'], up.inputs[0])
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = 8
    nz.inputs['Roughness'].default_value = 0.62; L.new(geo.outputs['Position'], nz.inputs['Vector'])
    pt = N.new('ShaderNodeMapRange'); pt.inputs['From Min'].default_value = 0.38; pt.inputs['From Max'].default_value = 0.72
    pt.inputs['To Min'].default_value = 0.35; L.new(nz.outputs['Fac'], pt.inputs[0])
    f = N.new('ShaderNodeMath', ); f.operation = 'MULTIPLY'; L.new(up.outputs[0], f.inputs[0]); L.new(pt.outputs[0], f.inputs[1])
    f2 = N.new('ShaderNodeMath'); f2.operation = 'MULTIPLY'; f2.inputs[1].default_value = amount; L.new(f.outputs[0], f2.inputs[0])
    _lerp_into(nt, b.inputs['Base Color'], col, f2.outputs[0], True)
    _lerp_into(nt, b.inputs['Roughness'], 0.92, f2.outputs[0], False)
    for k in ('Specular IOR Level',):
        if k in b.inputs:
            _lerp_into(nt, b.inputs[k], 0.2, f2.outputs[0], False)

def spines():
    m = bpy.data.materials['spine']; nt = m.node_tree; N, L = nt.nodes, nt.links; b = _bsdf(m)
    atlas = next(n for n in N if n.type == 'TEX_IMAGE' and n.image and n.image.name.startswith('atlas'))
    hs = next(n for n in N if n.type == 'HUE_SAT')
    met = b.inputs['Metallic'].links[0].from_node; met.inputs[1].default_value = 0.52     # gold foil is metal (and a little brushed)
    rr = b.inputs['Roughness'].links[0].from_node; rr.inputs['To Min'].default_value = 0.40; rr.inputs['To Max'].default_value = 0.28
    # bound leather is varnished: a soft sheen runs down the round of every spine
    if 'Coat Weight' in b.inputs:
        b.inputs['Coat Weight'].default_value = 0.12; b.inputs['Coat Roughness'].default_value = 0.34
    # rounder spines (a real backed binding bulges more), so every volume has its own highlight and seam
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.name.split('.')[0] == 'sp' and o.active_material == m:
            o.scale.y *= 1.45
    # each volume its own age: a touch lighter or darker, warmer or cooler
    oi = N.new('ShaderNodeObjectInfo')
    v = N.new('ShaderNodeMapRange'); v.inputs['To Min'].default_value = 0.73; v.inputs['To Max'].default_value = 0.85
    L.new(oi.outputs['Random'], v.inputs[0]); L.new(v.outputs[0], hs.inputs['Value'])
    r7 = N.new('ShaderNodeMath'); r7.operation = 'MULTIPLY'; r7.inputs[1].default_value = 7.31; L.new(oi.outputs['Random'], r7.inputs[0])
    fr = N.new('ShaderNodeMath'); fr.operation = 'FRACT'; L.new(r7.outputs[0], fr.inputs[0])
    hu = N.new('ShaderNodeMapRange'); hu.inputs['To Min'].default_value = 0.488; hu.inputs['To Max'].default_value = 0.512
    L.new(fr.outputs[0], hu.inputs[0]); L.new(hu.outputs[0], hs.inputs['Hue'])
    sa = N.new('ShaderNodeMapRange'); sa.inputs['To Min'].default_value = 0.93; sa.inputs['To Max'].default_value = 1.0
    L.new(fr.outputs[0], sa.inputs[0]); L.new(sa.outputs[0], hs.inputs['Saturation'])
    # head and tail of the spine rubbed pale where fingers pull the book out
    uv = N.new('ShaderNodeTexCoord'); sp = N.new('ShaderNodeSeparateXYZ'); L.new(uv.outputs['UV'], sp.inputs[0])
    lo = N.new('ShaderNodeMapRange'); lo.inputs['From Min'].default_value = 0.045; lo.inputs['From Max'].default_value = 0.0
    hi = N.new('ShaderNodeMapRange'); hi.inputs['From Min'].default_value = 0.955; hi.inputs['From Max'].default_value = 1.0
    L.new(sp.outputs['Y'], lo.inputs[0]); L.new(sp.outputs['Y'], hi.inputs[0])
    mx = N.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'; L.new(lo.outputs[0], mx.inputs[0]); L.new(hi.outputs[0], mx.inputs[1])
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 60; nz.inputs['Detail'].default_value = 6
    L.new(uv.outputs['Object'], nz.inputs['Vector'])
    wm = N.new('ShaderNodeMath'); wm.operation = 'MULTIPLY'; L.new(mx.outputs[0], wm.inputs[0]); L.new(nz.outputs['Fac'], wm.inputs[1])
    wear = N.new('ShaderNodeMath'); wear.operation = 'MULTIPLY'; wear.inputs[1].default_value = 0.75; L.new(wm.outputs[0], wear.inputs[0])
    _lerp_into(nt, b.inputs['Base Color'], (0.30, 0.22, 0.17, 1), wear.outputs[0], True)
    _lerp_into(nt, b.inputs['Roughness'], 0.75, wear.outputs[0], False)
    _lerp_into(nt, b.inputs['Metallic'], 0.0, wear.outputs[0], False)
    # the stamping is pressed into the leather
    bw = N.new('ShaderNodeRGBToBW'); L.new(atlas.outputs['Color'], bw.inputs[0])
    old = b.inputs['Normal'].links[0].from_node
    bp = N.new('ShaderNodeBump'); bp.invert = True; bp.inputs['Strength'].default_value = 0.22; bp.inputs['Distance'].default_value = 0.006
    L.new(bw.outputs[0], bp.inputs['Height']); L.new(old.outputs[0], bp.inputs['Normal']); L.new(bp.outputs[0], b.inputs['Normal'])

def dust():
    add_dust(bpy.data.materials['pages'], 0.55, 9.0, (0.30, 0.28, 0.25, 1))
    for k in ('cvf', 'cvx'):
        add_dust(bpy.data.materials[k], 0.45, 9.0)
    add_dust(bpy.data.materials['shelfw'], 0.30, 4.0, (0.30, 0.28, 0.26, 1))

def apply():
    if SCENE.get('library_realism'):
        return
    SCENE['library_realism'] = 1
    arrange(); spines(); dust()

if __name__ == '__main__' and 'base_dir' not in globals():
    apply()
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
elif 'base_dir' in globals():
    apply()
