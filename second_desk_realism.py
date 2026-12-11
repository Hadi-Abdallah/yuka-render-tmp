# Realism pass for the second desk, run by rebuild_tablet_scene.py just before it saves
# (exec'd in its globals: bpy, math, np, Vector, Matrix, collection, box, cylinder, tube, bevel,
# move_to_set, material, tablet, top, floor, x, y, base_dir ...). 1 scene unit = 10 cm.
import math
import numpy as np
import bpy
from mathutils import Matrix, Vector

MM = .01   # one millimetre in scene units


def node_tree(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    return nt.nodes, nt.links


def math_op(nodes, links, op, a, b=None, clamp=False):
    n = nodes.new('ShaderNodeMath')
    n.operation = op
    n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            links.new(v, n.inputs[i])
    return n.outputs[0]


def map_range(nodes, links, value, a, b, c, d):
    n = nodes.new('ShaderNodeMapRange')
    links.new(value, n.inputs['Value'])
    n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = a, b
    n.inputs['To Min'].default_value, n.inputs['To Max'].default_value = c, d
    return n.outputs['Result']


def noise(nodes, links, vector, scale, detail=4, rough=.55, dims='3D'):
    n = nodes.new('ShaderNodeTexNoise')
    n.noise_dimensions = dims
    n.inputs['Scale'].default_value = scale
    n.inputs['Detail'].default_value = detail
    n.inputs['Roughness'].default_value = rough
    if vector is not None:
        links.new(vector, n.inputs['Vector'])
    return n.outputs['Fac']


def image(nodes, links, path, colorspace, vector, projection='FLAT', blend=0):
    n = nodes.new('ShaderNodeTexImage')
    n.image = bpy.data.images.load(str(path))
    n.image.colorspace_settings.name = colorspace
    n.image.pack()
    n.projection = projection
    n.projection_blend = blend
    n.interpolation = 'Cubic'
    links.new(vector, n.inputs['Vector'])
    return n


# ----------------------------------------------------------------------------------------------
# 1. Oiled walnut top: scanned veneer (1 m tile) with an oil finish, satin coat and real use.
walnut = bpy.data.materials['Secondary desk | oiled American walnut']
nodes, links = node_tree(walnut)
coords = nodes.new('ShaderNodeTexCoord')
to_metres = nodes.new('ShaderNodeMapping')
to_metres.inputs['Scale'].default_value = (.1, .1, .1)          # tile = 1 m = 10 units
to_metres.inputs['Location'].default_value = (.37, .21, 0)       # pick a lively part of the flitch
links.new(coords.outputs['Object'], to_metres.inputs['Vector'])
veneer = base_dir/'room-assets'/'natural_walnut_veneer'/'textures'
diff = image(nodes, links, veneer/'natural_walnut_veneer_diff_4k.jpg', 'sRGB', to_metres.outputs[0], 'BOX', .18)
rough_img = image(nodes, links, veneer/'natural_walnut_veneer_rough_4k.jpg', 'Non-Color', to_metres.outputs[0], 'BOX', .18)
nrm_img = image(nodes, links, veneer/'natural_walnut_veneer_nor_gl_4k.jpg', 'Non-Color', to_metres.outputs[0], 'BOX', .18)
# Oil darkens and warms raw walnut: deepen the scan (gamma) and pull it toward chocolate brown.
oiled = nodes.new('ShaderNodeGamma')
oiled.inputs['Gamma'].default_value = 1.30
links.new(diff.outputs['Color'], oiled.inputs['Color'])
warm = nodes.new('ShaderNodeMixRGB')
warm.blend_type = 'MULTIPLY'
warm.inputs[0].default_value = 1
warm.inputs[2].default_value = (.80, .50, .33, 1)
# Finished veneer shows much quieter figure than the raw scan: pull 35 % toward its mean.
calm = nodes.new('ShaderNodeMixRGB')
calm.inputs[0].default_value = .35
links.new(oiled.outputs[0], calm.inputs[1])
calm.inputs[2].default_value = (.30, .30, .30, 1)
links.new(calm.outputs[0], warm.inputs[1])
sat = nodes.new('ShaderNodeHueSaturation')
sat.inputs['Saturation'].default_value = 1.05
sat.inputs['Value'].default_value = .60
links.new(warm.outputs[0], sat.inputs['Color'])
bsdf = nodes.new('ShaderNodeBsdfPrincipled')
links.new(sat.outputs['Color'], bsdf.inputs['Base Color'])
# Satin oil: the scan's pore roughness, then use. Forearms polish a band along the front edge;
# fine dust settles toward the back; a few soft smudges.
world_y = nodes.new('ShaderNodeSeparateXYZ')
links.new(coords.outputs['Object'], world_y.inputs[0])
front_band = map_range(nodes, links, world_y.outputs['Y'], -2.6, -.6, 1, 0)     # object Y (front = -2.78)
smudge = map_range(nodes, links, noise(nodes, links, coords.outputs['Object'], 1.7, 3, .5), .48, .66, 0, 1)
base_rough = map_range(nodes, links, rough_img.outputs['Color'], 0, 1, .34, .52)
r1 = math_op(nodes, links, 'SUBTRACT', base_rough, math_op(nodes, links, 'MULTIPLY', front_band, .10))
r2 = math_op(nodes, links, 'ADD', r1, math_op(nodes, links, 'MULTIPLY', smudge, .07))
links.new(r2, bsdf.inputs['Roughness'])
bsdf.inputs['Coat Weight'].default_value = .22
bsdf.inputs['Coat Roughness'].default_value = .24
nmap = nodes.new('ShaderNodeNormalMap')
nmap.inputs['Strength'].default_value = .55
links.new(nrm_img.outputs['Color'], nmap.inputs['Color'])
# Hairline scratches in the finish: long thin anisotropic noise, only in the coat.
stretch = nodes.new('ShaderNodeMapping')
stretch.inputs['Scale'].default_value = (2.0, 60.0, 60.0)
stretch.inputs['Rotation'].default_value = (0, 0, .35)
links.new(coords.outputs['Object'], stretch.inputs['Vector'])
scratch = map_range(nodes, links, noise(nodes, links, stretch.outputs[0], 3.0, 2, .4), .70, .76, 0, 1)
scratch_bump = nodes.new('ShaderNodeBump')
scratch_bump.inputs['Strength'].default_value = .06
scratch_bump.inputs['Distance'].default_value = .002
links.new(scratch, scratch_bump.inputs['Height'])
links.new(nmap.outputs['Normal'], scratch_bump.inputs['Normal'])
links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])
links.new(scratch_bump.outputs['Normal'], bsdf.inputs['Coat Normal'])
out = nodes.new('ShaderNodeOutputMaterial')
links.new(bsdf.outputs[0], out.inputs['Surface'])

# ----------------------------------------------------------------------------------------------
# 2. Powder-coated steel legs and rails: orange-peel texture, satin sheen, scuffs near the floor.
powder = bpy.data.materials['Powder coated graphite']
nodes, links = node_tree(powder)
coords = nodes.new('ShaderNodeTexCoord')
bsdf = nodes.new('ShaderNodeBsdfPrincipled')
grime = noise(nodes, links, coords.outputs['Object'], 3.0, 5, .6)
tone = map_range(nodes, links, grime, .3, .7, .036, .050)
col = nodes.new('ShaderNodeCombineColor')
links.new(tone, col.inputs[0]); links.new(tone, col.inputs[1])
links.new(math_op(nodes, links, 'MULTIPLY', tone, .95), col.inputs[2])
links.new(col.outputs[0], bsdf.inputs['Base Color'])
bsdf.inputs['Metallic'].default_value = 0
# Satin powder coat; rubbed shinier where feet and shoes touch (world height near the floor).
geo = nodes.new('ShaderNodeNewGeometry')
height = nodes.new('ShaderNodeSeparateXYZ')
links.new(geo.outputs['Position'], height.inputs[0])
near_floor = map_range(nodes, links, height.outputs['Z'], floor+.2, floor+2.2, 1, 0)
scuff = map_range(nodes, links, noise(nodes, links, coords.outputs['Object'], 9.0, 6, .7), .52, .62, 0, 1)
worn = math_op(nodes, links, 'MULTIPLY', near_floor, scuff)
r = math_op(nodes, links, 'SUBTRACT', map_range(nodes, links, grime, 0, 1, .46, .58),
            math_op(nodes, links, 'MULTIPLY', worn, .22))
links.new(r, bsdf.inputs['Roughness'])
bsdf.inputs['Specular IOR Level'].default_value = .5
peel = noise(nodes, links, coords.outputs['Object'], 55.0, 2, .45)     # ~2 mm orange peel
bump = nodes.new('ShaderNodeBump')
bump.inputs['Strength'].default_value = .16
bump.inputs['Distance'].default_value = .004
links.new(peel, bump.inputs['Height'])
links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
out = nodes.new('ShaderNodeOutputMaterial')
links.new(bsdf.outputs[0], out.inputs['Surface'])

# ----------------------------------------------------------------------------------------------
# 3. iPad display: an OLED under glossy anti-reflective glass. Any video is letterboxed into the
#    4:3 panel the way iPadOS shows it (never stretched); outside the picture the OLED is off.
screen = bpy.data.materials['Continuous anti-reflective cover glass']
nt = screen.node_tree
movie = nt.nodes['Tablet playback']
for n in list(nt.nodes):
    if n != movie:
        nt.nodes.remove(n)
nodes, links = nt.nodes, nt.links
uv = nodes.new('ShaderNodeUVMap')
uv.uv_map = 'Display UV'
fit = nodes.new('ShaderNodeMapping')
img_w, img_h = movie.image.size
panel_aspect = 4/3
if img_w and img_h:
    aspect = img_w/img_h
    su, sv = (1, aspect/panel_aspect) if aspect > panel_aspect else (panel_aspect/aspect, 1)
else:
    su = sv = 1
fit.inputs['Scale'].default_value = (su, sv, 1)
fit.inputs['Location'].default_value = (.5-.5*su, .5-.5*sv, 0)
links.new(uv.outputs['UV'], fit.inputs['Vector'])
links.new(fit.outputs[0], movie.inputs['Vector'])
movie.extension = 'CLIP'
movie.interpolation = 'Cubic'
# Panel brightness. Video is sRGB-encoded; the image node decodes it to scene-linear.
# DISPLAY_NITS scales it (200 nits ~ the iPad on a typical indoor brightness setting).
nits = float(__import__('os').environ.get('DISPLAY_NITS', 200))
strength = .55*nits/200
geo = nodes.new('ShaderNodeLayerWeight')
geo.inputs['Blend'].default_value = .5
angle_dim = map_range(nodes, links, geo.outputs['Facing'], 0, 1, 1.0, .82)   # OLED holds up off-axis
uvsep = nodes.new('ShaderNodeSeparateXYZ')
links.new(uv.outputs['UV'], uvsep.inputs[0])
def edge_dist(axis):
    d = math_op(nodes, links, 'MINIMUM', axis, math_op(nodes, links, 'SUBTRACT', 1, axis))
    return d
edge = math_op(nodes, links, 'MINIMUM', edge_dist(uvsep.outputs['X']), edge_dist(uvsep.outputs['Y']))
rim = map_range(nodes, links, edge, 0, .004, .55, 1)       # last ~1 mm under the mask is slightly dim
emit = math_op(nodes, links, 'MULTIPLY', math_op(nodes, links, 'MULTIPLY', angle_dim, rim), strength)
bsdf = nodes.new('ShaderNodeBsdfPrincipled')
bsdf.inputs['Base Color'].default_value = (.0035, .0037, .0042, 1)   # switched-off OLED behind glass
links.new(movie.outputs['Color'], bsdf.inputs['Emission Color'])
links.new(emit, bsdf.inputs['Emission Strength'])
bsdf.inputs['Specular IOR Level'].default_value = .24            # anti-reflective coating (~2 %)
bsdf.inputs['IOR'].default_value = 1.52
# Glass is mirror-smooth except a few greasy fingerprints near where a hand reaches, and dust.
obj = nodes.new('ShaderNodeTexCoord')
blob = nodes.new('ShaderNodeTexVoronoi')
blob.inputs['Scale'].default_value = 7.0
blob.inputs['Randomness'].default_value = .9
links.new(uv.outputs['UV'], blob.inputs['Vector'])
spots = map_range(nodes, links, blob.outputs['Distance'], .05, .22, 1, 0)
ridges = map_range(nodes, links, noise(nodes, links, uv.outputs['UV'], 260, 2, .3), .45, .6, .2, 1)
prints = math_op(nodes, links, 'MULTIPLY', spots, ridges)
lower_right = map_range(nodes, links, math_op(nodes, links, 'SUBTRACT', uvsep.outputs['X'], uvsep.outputs['Y']), .0, .6, .25, 1)
greasy = math_op(nodes, links, 'MULTIPLY', prints, lower_right)
dust_v = nodes.new('ShaderNodeTexVoronoi')
dust_v.inputs['Scale'].default_value = 140
links.new(uv.outputs['UV'], dust_v.inputs['Vector'])
dust = map_range(nodes, links, dust_v.outputs['Distance'], .0, .045, 1, 0)
dust = math_op(nodes, links, 'MULTIPLY', dust, map_range(nodes, links, noise(nodes, links, uv.outputs['UV'], 9, 2, .5), .58, .66, 0, 1))
gloss = math_op(nodes, links, 'ADD', .012, math_op(nodes, links, 'MULTIPLY', greasy, .16))
links.new(math_op(nodes, links, 'ADD', gloss, math_op(nodes, links, 'MULTIPLY', dust, .5)), bsdf.inputs['Roughness'])
out = nodes.new('ShaderNodeOutputMaterial')
links.new(bsdf.outputs[0], out.inputs['Surface'])

# The black mask under the same glass: no emission, same glossy surface.
mask = bpy.data.materials['Printed black mask beneath the same cover glass']
m_nodes, m_links = node_tree(mask)
mb = m_nodes.new('ShaderNodeBsdfPrincipled')
mb.inputs['Base Color'].default_value = (.003, .003, .0035, 1)
mb.inputs['Roughness'].default_value = .014
mb.inputs['Specular IOR Level'].default_value = .24
m_links.new(mb.outputs[0], m_nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])

# Bead-blasted anodised aluminium (Space Black): fully metallic, fine sparkle, soft highlights.
alu = bpy.data.materials['Anodized Space Black']
nodes, links = node_tree(alu)
coords = nodes.new('ShaderNodeTexCoord')
ab = nodes.new('ShaderNodeBsdfPrincipled')
ab.inputs['Base Color'].default_value = (.060, .062, .066, 1)
ab.inputs['Metallic'].default_value = 1
links.new(map_range(nodes, links, noise(nodes, links, coords.outputs['Object'], 400, 1, .5), 0, 1, .27, .36), ab.inputs['Roughness'])
blast = nodes.new('ShaderNodeBump')
blast.inputs['Strength'].default_value = .05
blast.inputs['Distance'].default_value = .0005
links.new(noise(nodes, links, coords.outputs['Object'], 900, 1, .5), blast.inputs['Height'])
links.new(blast.outputs['Normal'], ab.inputs['Normal'])
links.new(ab.outputs[0], nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])

# ----------------------------------------------------------------------------------------------
# 4. Everyday school stationery, as found in Gulf and Levant classrooms (no brand marks):
#    a clear hexagonal ballpoint with a blue cap, a yellow/black striped HB pencil, an eraser.
for name in [o.name for o in collection.objects if o.name.startswith('Room prop | stationery')]:
    bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)


def principled(name, color, rough, **inputs):
    mat = bpy.data.materials.new(name)
    nodes, links = node_tree(mat)
    b = nodes.new('ShaderNodeBsdfPrincipled')
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    for key, value in inputs.items():
        b.inputs[key.replace('_', ' ')].default_value = value
    links.new(b.outputs[0], nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
    mat.diffuse_color = (*color, 1)
    return mat


clear_ps = principled('Clear polystyrene pen barrel', (.97, .98, 1.0), .015,
                      Transmission_Weight=1.0, IOR=1.59)
ink_tube = principled('Translucent polypropylene ink tube', (.95, .95, .93), .32,
                      Transmission_Weight=.25, IOR=1.49)
blue_ink = principled('Blue ballpoint paste', (.006, .012, .095), .12)
cap_blue = principled('Blue polypropylene pen cap', (.012, .055, .42), .32,
                      Subsurface_Weight=.25, Subsurface_Radius=(.3, .3, .9))
tip_brass = principled('Brass ballpoint tip', (.80, .58, .30), .22, Metallic=1.0)
tip_ball = principled('Tungsten carbide ball', (.55, .55, .56), .10, Metallic=1.0)
graphite = principled('Pencil graphite core', (.045, .045, .05), .42, Metallic=.45)
red_dip = principled('Red dipped pencil end', (.40, .012, .012), .26, Coat_Weight=.3)
eraser_mat = principled('White vinyl eraser', (.82, .82, .79), .62,
                        Subsurface_Weight=.3, Subsurface_Radius=(.4, .4, .4))

# Sharpened cedar: pale wood with fine grain along the pencil.
cedar = bpy.data.materials.new('Sharpened incense cedar')
nodes, links = node_tree(cedar)
c = nodes.new('ShaderNodeTexCoord')
grain = nodes.new('ShaderNodeMapping')
grain.inputs['Scale'].default_value = (90, 90, 8)
links.new(c.outputs['Object'], grain.inputs['Vector'])
g = noise(nodes, links, grain.outputs[0], 1.0, 6, .6)
cb = nodes.new('ShaderNodeBsdfPrincipled')
wood_col = nodes.new('ShaderNodeValToRGB')
wood_col.color_ramp.elements[0].color = (.42, .25, .13, 1)
wood_col.color_ramp.elements[1].color = (.62, .42, .25, 1)
links.new(g, wood_col.inputs['Fac'])
links.new(wood_col.outputs['Color'], cb.inputs['Base Color'])
cb.inputs['Roughness'].default_value = .72
links.new(cb.outputs[0], nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])

# Lacquered barrel: yellow along the six edges, black over the faces, glossy lacquer coat.
stripes = bpy.data.materials.new('Yellow and black striped pencil lacquer')
nodes, links = node_tree(stripes)
c = nodes.new('ShaderNodeTexCoord')
sep = nodes.new('ShaderNodeSeparateXYZ')
links.new(c.outputs['Object'], sep.inputs[0])
ang = math_op(nodes, links, 'ARCTAN2', sep.outputs['Y'], sep.outputs['X'])
deg = math_op(nodes, links, 'MULTIPLY', ang, 180/math.pi)
to_corner = math_op(nodes, links, 'PINGPONG', math_op(nodes, links, 'ADD', deg, 360), 30)  # 0 at a corner, 30 mid-face
yellow_band = math_op(nodes, links, 'LESS_THAN', to_corner, 18.0)
mix = nodes.new('ShaderNodeMixRGB')
mix.inputs[1].default_value = (.012, .012, .012, 1)
mix.inputs[2].default_value = (.80, .52, .02, 1)
links.new(yellow_band, mix.inputs[0])
sb = nodes.new('ShaderNodeBsdfPrincipled')
links.new(mix.outputs[0], sb.inputs['Base Color'])
sb.inputs['Roughness'].default_value = .30
sb.inputs['Coat Weight'].default_value = .5
sb.inputs['Coat Roughness'].default_value = .12
# Handling wear: tiny chips and a dull band where fingers hold it.
wear = map_range(nodes, links, noise(nodes, links, c.outputs['Object'], 160, 3, .6), .66, .70, 0, 1)
links.new(math_op(nodes, links, 'ADD', .30, math_op(nodes, links, 'MULTIPLY', wear, .3)), sb.inputs['Roughness'])
links.new(sb.outputs[0], nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])


def part(kind, parent, z0, z1, r0, r1=None, mat=None, sides=48, edge=0.0, name='part'):
    """A prism/cone along the parent's local Z, from z0 to z1 (mm), radius r0 -> r1 (mm)."""
    r1 = r0 if r1 is None else r1
    depth = (z1-z0)*MM
    if kind == 'cone':
        bpy.ops.mesh.primitive_cone_add(vertices=sides, radius1=r0*MM, radius2=r1*MM, depth=depth)
    else:
        bpy.ops.mesh.primitive_cylinder_add(vertices=sides, radius=r0*MM, depth=depth)
    ob = move_to_set(bpy.context.object, name, mat)
    ob.parent = parent
    ob.location = (0, 0, (z0+z1)/2*MM)
    for f in ob.data.polygons:
        f.use_smooth = sides > 8 and len(f.vertices) == 4
    if edge:
        bevel(ob, edge*MM)
        ob.modifiers['Edge highlight'].limit_method = 'ANGLE'
        ob.modifiers['Edge highlight'].segments = 3
    return ob


def lying(name, centre_xy, heading_deg, axis_height_mm, pitch_deg=0.0):
    """An empty whose local Z lies along the desk at heading, local Y up (a hex rests on a face)."""
    e = bpy.data.objects.new(name, None)
    collection.objects.link(e)
    h = math.radians(heading_deg)
    zdir = Vector((math.cos(h), math.sin(h), 0))
    ydir = Vector((0, 0, 1))
    rot = Matrix.Rotation(math.radians(pitch_deg), 3, zdir.cross(ydir))
    zdir, ydir = rot @ zdir, rot @ ydir
    xdir = ydir.cross(zdir)
    m = Matrix((xdir, ydir, zdir)).transposed().to_4x4()
    m.translation = Vector((*centre_xy, top + axis_height_mm*MM))
    e.matrix_world = m
    return e


# Ballpoint: 7.5 mm across flats, 149 mm with the cap posted on the back end.
pen = lying('Clear hexagonal ballpoint pen', (15.62, -.42), 118, 4.0, -.45)
pen.location -= Vector((math.cos(math.radians(118)), math.sin(math.radians(118)), 0))*.75
part('cone', pen, 0, .7, .25, .55, tip_ball, 24, name='Writing ball')
part('cone', pen, .5, 4.0, .55, 1.25, tip_brass, 32, name='Brass tip socket')
part('cone', pen, 3.8, 16.5, 1.35, 3.9, clear_ps, 48, name='Clear tapered nose')
part('cyl', pen, 16, 143, 4.33, mat=clear_ps, sides=6, edge=.45, name='Hexagonal clear barrel')
part('cyl', pen, 5.0, 132, 1.5, mat=ink_tube, sides=24, name='Ink refill tube')
part('cyl', pen, 5.5, 88, 1.05, mat=blue_ink, sides=24, name='Remaining blue ink')
part('cyl', pen, 140, 146, 2.7, mat=cap_blue, sides=24, edge=.3, name='Blue end plug')
part('cyl', pen, 121, 154, 4.75, mat=cap_blue, sides=32, edge=.6, name='Posted blue cap')
clip = part('cyl', pen, 126, 151, 1, mat=cap_blue, sides=4, edge=.3, name='Cap clip')
clip.scale = (1.0, .75, 1)
clip.location.y = 5.6*MM
clip.rotation_euler.z = math.pi/4

# HB pencil: 7 mm across flats, sharpened down to 128 mm.
pencil = lying('Yellow and black striped HB pencil', (12.15, 2.58), 4, 3.5)
part('cone', pencil, 0, 2.4, .32, .95, graphite, 24, name='Graphite point')
part('cone', pencil, 2.2, 19, .95, 3.95, cedar, 14, name='Sharpened cedar cone')
part('cyl', pencil, 16, 123, 4.04, mat=stripes, sides=6, edge=.35, name='Lacquered hexagonal barrel')
part('cyl', pencil, 123, 128, 4.06, mat=red_dip, sides=6, edge=.9, name='Red dipped end')

# Eraser: 41 x 20 x 11 mm, corners worn round from use, a few crumbs near the notebook.
bpy.ops.mesh.primitive_cube_add(size=1, location=(12.32, 2.05, top + 5.5*MM))
er = bpy.context.object
er.scale = (4.1*MM*10, 2.0*MM*10, 1.1*MM*10)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
er.rotation_euler.z = math.radians(24)
move_to_set(er, 'Used white eraser', eraser_mat)
bevel(er, 2.2*MM)
rng = np.random.default_rng(7)
for i in range(9):
    px, py = 13.35 + rng.normal(0, .3), -1.03 + rng.normal(0, .06)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=.35*MM,
                                         location=(px, py, top + .3*MM))
    cr = move_to_set(bpy.context.object, 'Eraser crumb', eraser_mat)
    cr.scale = (rng.uniform(2.5, 6), 1, .8)
    cr.rotation_euler.z = rng.uniform(0, math.pi)

# ----------------------------------------------------------------------------------------------
# 5. Charging cable: white braided USB-C, simulated as a real cable (gravity, bending stiffness,
#    a little coil memory, friction) from the iPad to a charger on a floor power strip.
for name in ('USB-C cable with tabletop slack',):
    ob = bpy.data.objects.get(name)
    if ob:
        bpy.data.objects.remove(ob, do_unlink=True)
white_plastic = principled('Glossy white charger plastic', (.80, .80, .78), .28,
                           Subsurface_Weight=.15, Subsurface_Radius=(.2, .2, .2))
braid = bpy.data.materials.new('White braided cable jacket')
nodes, links = node_tree(braid)
c = nodes.new('ShaderNodeTexCoord')
bb = nodes.new('ShaderNodeBsdfPrincipled')
links.new(map_range(nodes, links, noise(nodes, links, c.outputs['Object'], 12, 3, .5), 0, 1, .66, .76), bb.inputs['Base Color'])
bb.inputs['Roughness'].default_value = .62
bb.inputs['Sheen Weight'].default_value = .5
bb.inputs['Sheen Roughness'].default_value = .35
weave = nodes.new('ShaderNodeBump')
weave.inputs['Strength'].default_value = .35
weave.inputs['Distance'].default_value = .002
links.new(noise(nodes, links, c.outputs['Object'], 1400, 2, .5), weave.inputs['Height'])
links.new(weave.outputs['Normal'], bb.inputs['Normal'])
links.new(bb.outputs[0], nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
for name in ('USB-C moulded plug', 'Connector strain relief'):
    for ob in [o for o in collection.objects if o.name.startswith(name)]:
        ob.data.materials.clear()
        ob.data.materials.append(white_plastic if 'plug' in name else braid)
        if 'Edge highlight' in ob.modifiers:
            ob.modifiers['Edge highlight'].width = .016 if 'plug' in name else .012

# Floor power strip (type G sockets) behind the desk, a cube charger in the second socket.
strip_c = Vector((17.9, 6.35, floor + .20))
box('Floor power strip body', strip_c, (3.10, .58, .40), white_plastic, .07)
socket_plate = principled('Socket shutter plate', (.70, .70, .68), .35)
hole = principled('Dark socket aperture', (.01, .01, .01), .8)
for i in range(4):
    sx = strip_c.x - 1.05 + i*.62
    box('Recessed socket face', (sx, strip_c.y, strip_c.z+.199), (.50, .44, .012), socket_plate, .02)
    if i == 1:
        continue
    box('Earth pin aperture', (sx, strip_c.y+.09, strip_c.z+.202), (.04, .08, .01), hole, .004)
    for dx in (-.11, .11):
        box('Line pin aperture', (sx+dx, strip_c.y-.11, strip_c.z+.202), (.08, .04, .01), hole, .004)
switch_red = bpy.data.materials.new('Glowing red rocker switch')
nodes, links = node_tree(switch_red)
sw = nodes.new('ShaderNodeBsdfPrincipled')
sw.inputs['Base Color'].default_value = (.5, .02, .01, 1)
sw.inputs['Roughness'].default_value = .25
sw.inputs['Emission Color'].default_value = (1, .06, .02, 1)
sw.inputs['Emission Strength'].default_value = 1.6
links.new(sw.outputs[0], nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
box('Illuminated rocker switch', (strip_c.x+1.33, strip_c.y, strip_c.z+.215), (.22, .30, .06), switch_red, .02)
brick_c = Vector((strip_c.x-.43, strip_c.y, strip_c.z+.20+.17))
box('USB-C power adapter', brick_c, (.33, .34, .34), white_plastic, .035)
port_top = brick_c + Vector((0, 0, .17))
box('Adapter USB-C plug boot', port_top + Vector((0, 0, .055)), (.10, .056, .11), white_plastic, .016)
box('Adapter strain relief', port_top + Vector((0, 0, .14)), (.06, .06, .07), braid, .012)
cord_points = [strip_c + Vector((1.62, 0, -.1)), strip_c + Vector((2.05, .25, -.17)),
               Vector((19.35, 8.9, floor+.03)), Vector((18.95, 12.5, floor+.03)), Vector((18.85, 15.0, floor+.03))]
tube('Power strip cord to the wall', cord_points, .032, white_plastic)

# --- rope simulation ---------------------------------------------------------------------------
bpy.context.view_layer.update()
R = .019                                   # 3.8 mm braided cable
L0 = .05                                   # 5 mm segments
tm = tablet.matrix_world
exit_dir = (tm.to_3x3() @ Vector((1, 0, 0))).normalized()
start = tm @ Vector((1.63, 0, 0))
head = [start + exit_dir*(i*L0) for i in range(4)]                 # strain relief stays straight
tail = [port_top + Vector((0, 0, .175 + (3-i)*L0)) for i in range(4)]
control = [head[-1], head[-1] + exit_dir*.35 + Vector((0, -.05, -.25)),
           Vector((18.55, .55, top+R)), Vector((19.25, 1.75, top+R)), Vector((18.95, 3.35, top+R)),
           Vector((18.72, 4.40, top+.02)), Vector((18.66, 4.62, floor+2.2)),
           Vector((18.45, 5.15, floor+R)), Vector((17.85, 5.75, floor+R)), tail[0] + Vector((0, -.12, .25)), tail[0]]

def catmull(points, n):
    pts = [points[0]] + points + [points[-1]]
    out = []
    for i in range(1, len(pts)-2):
        p0, p1, p2, p3 = (np.array(pts[j]) for j in (i-1, i, i+1, i+2))
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(.5*((2*p1) + (-p0+p2)*t + (2*p0-5*p1+4*p2-p3)*t*t + (-p0+3*p1-3*p2+p3)*t**3))
    out.append(np.array(points[-1]))
    return np.array(out)

dense = catmull([tuple(v) for v in control], 60)
seg = np.linalg.norm(np.diff(dense, axis=0), axis=1)
arc = np.concatenate([[0], np.cumsum(seg)])
slack = 1.035
count = int(arc[-1]*slack/L0)
samples = np.linspace(0, arc[-1], count+1)
pos = np.stack([np.interp(samples, arc, dense[:, k]) for k in range(3)], 1)
rng = np.random.default_rng(11)
pos[:, :2] += rng.normal(0, .002, (len(pos), 2))
P = np.vstack([np.array(head[:-1]), pos, np.array(tail[1:])])
n = len(P)
pin_head, pin_tail = len(head)-1, len(tail)-1
fixed = np.zeros(n, bool); fixed[:pin_head+1] = True; fixed[-(pin_tail+1):] = True
anchor = P.copy()
prev = P.copy()
rest_bend = 2*L0*np.cos(np.radians(rng.uniform(0, 7, n))/2)       # mild coil memory
g = np.array([0, 0, -98.1])*(1/300)**2
desk_c = np.array([x, y-.005, top-.15]); desk_h = np.array([4.625, 2.775, .15]); er_ = .055

def collide(p):
    q = np.abs(p - desk_c) - (desk_h - er_)
    qpos = np.maximum(q, 0)
    outside = np.linalg.norm(qpos, axis=1)
    d = outside + np.minimum(q.max(1), 0) - er_
    hit = d < R
    if hit.any():
        nrm = np.where(outside[:, None] > 1e-9, np.sign(p-desk_c)*qpos/np.maximum(outside, 1e-9)[:, None], 0)
        inside = outside <= 1e-9
        if inside.any():
            ax = q[inside].argmax(1)
            nn = np.zeros((inside.sum(), 3)); nn[np.arange(len(ax)), ax] = np.sign((p-desk_c)[inside][np.arange(len(ax)), ax])
            nrm[inside] = nn
        p[hit] += nrm[hit]*(R - d[hit])[:, None]
    low = p[:, 2] < floor + R
    p[low, 2] = floor + R
    return hit | low

for step in range(1800):
    vel = (P - prev)*.985
    prev = P.copy()
    P = P + vel + g
    rest = P.copy()
    for it in range(22):
        for parity in (0, 1):
            i = np.arange(parity, n-1, 2)
            dvec = P[i+1]-P[i]; dl = np.linalg.norm(dvec, axis=1)
            corr = ((dl-L0)/np.maximum(dl, 1e-9))[:, None]*dvec*.5
            P[i] += corr; P[i+1] -= corr
        for group in ((0, 1), (2, 3)):
            i = np.array([k for k in range(n-2) if k % 4 in group])
            dvec = P[i+2]-P[i]; dl = np.linalg.norm(dvec, axis=1)
            short = dl < rest_bend[i+1]
            corr = ((dl-rest_bend[i+1])/np.maximum(dl, 1e-9))[:, None]*dvec*.5*.22*short[:, None]
            P[i] += corr; P[i+2] -= corr
        P[fixed] = anchor[fixed]
        contact = collide(P)
        # Static friction (braid on oiled wood / floor): a resting point barely slides sideways.
        P[contact, :2] = rest[contact, :2] + (P[contact, :2]-rest[contact, :2])*.18
    prev[contact] = P[contact]
    P[fixed] = anchor[fixed]

np.save(str(base_dir/'tex'/'.cable-debug.npy'), P)
points = [Vector(p) for p in P[::2]]
if (n-1) % 2:
    points.append(Vector(P[-1]))
tube('White braided USB-C charging cable', points, R, braid)
print('cable', n, 'points', round(float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())*10, 1), 'cm')

# ----------------------------------------------------------------------------------------------
# 6. Notebook paper: fibres, slight translucency, pen grooves under the writing, faint
#    show-through of the other side and handling grey near the fold.
paper = bpy.data.materials['Thin school notebook paper']
nt = paper.node_tree
nodes, links = nt.nodes, nt.links
pb = nodes['Principled BSDF']
out = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL')
writing = next(n for n in nodes if n.type == 'TEX_IMAGE' and n.image and 'handwriting' in n.image.name)
uvc = next(n for n in nodes if n.type == 'TEX_COORD')
base_link = pb.inputs['Base Color'].links[0].from_socket
# Mirror the writing (show-through from the back of the leaf) at very low strength.
mirror = nodes.new('ShaderNodeMapping')
mirror.inputs['Scale'].default_value = (-1, 1, 1)
mirror.inputs['Location'].default_value = (1, 0, 0)
links.new(uvc.outputs['UV'], mirror.inputs['Vector'])
back = nodes.new('ShaderNodeTexImage')
back.image = writing.image
back.interpolation = 'Cubic'
links.new(mirror.outputs[0], back.inputs['Vector'])
ghost = nodes.new('ShaderNodeMixRGB')
links.new(math_op(nodes, links, 'MULTIPLY', back.outputs['Alpha'], .07), ghost.inputs[0])
links.new(base_link, ghost.inputs[1])
ghost.inputs[2].default_value = (.30, .33, .45, 1)
# Handling grey toward the fold and the lower outer corners.
sepuv = nodes.new('ShaderNodeSeparateXYZ')
links.new(uvc.outputs['UV'], sepuv.inputs[0])
fold = map_range(nodes, links, math_op(nodes, links, 'ABSOLUTE', math_op(nodes, links, 'SUBTRACT', sepuv.outputs['X'], .5)), 0, .06, 1, 0)
blot = map_range(nodes, links, noise(nodes, links, uvc.outputs['UV'], 6, 3, .55), .5, .7, 0, 1)
handled = math_op(nodes, links, 'ADD', math_op(nodes, links, 'MULTIPLY', fold, .08), math_op(nodes, links, 'MULTIPLY', blot, .035))
grey = nodes.new('ShaderNodeMixRGB')
grey.blend_type = 'MULTIPLY'
links.new(handled, grey.inputs[0])
links.new(ghost.outputs[0], grey.inputs[1])
grey.inputs[2].default_value = (.80, .78, .74, 1)
# Writing still sits on top (it was already mixed into base_link; re-mix so grey stays under ink).
links.new(grey.outputs[0], pb.inputs['Base Color'])
# Fibres + pen grooves.
fib = nodes.new('ShaderNodeMapping')
fib.inputs['Scale'].default_value = (3.30, 2.15, 1)
links.new(uvc.outputs['UV'], fib.inputs['Vector'])
fibres = noise(nodes, links, fib.outputs[0], 900, 6, .7)
height = math_op(nodes, links, 'SUBTRACT', math_op(nodes, links, 'MULTIPLY', fibres, .35), writing.outputs['Alpha'])
pbump = nodes.new('ShaderNodeBump')
pbump.inputs['Strength'].default_value = .12
pbump.inputs['Distance'].default_value = .0015
links.new(height, pbump.inputs['Height'])
links.new(pbump.outputs['Normal'], pb.inputs['Normal'])
pb.inputs['Sheen Weight'].default_value = .2
# 80 g paper passes ~10 % of light: soften with a translucent layer.
tl = nodes.new('ShaderNodeBsdfTranslucent')
links.new(grey.outputs[0], tl.inputs['Color'])
mixp = nodes.new('ShaderNodeMixShader')
mixp.inputs[0].default_value = .12
links.new(pb.outputs[0], mixp.inputs[1])
links.new(tl.outputs[0], mixp.inputs[2])
links.new(mixp.outputs[0], out.inputs['Surface'])
