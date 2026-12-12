import math
import os
import random
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

scene = bpy.context.scene
collection = bpy.data.collections.new('Second desk | YukaLab')
scene.collection.children.link(collection)
base_dir = Path(bpy.data.filepath).parent
top = -0.32
floor = -7.55
x, y = 16.0, 1.55


def move_to_set(obj, name, material):
    obj.name = name
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj


def material(name, color, roughness=.45, metallic=0, grain=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    if grain:
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 135
        coord = nodes.new('ShaderNodeTexCoord')
        links.new(coord.outputs['Object'], noise.inputs['Vector'])
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = .21
        bump.inputs['Distance'].default_value = grain
        links.new(noise.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return mat


def bevel(obj, width):
    if width:
        mod = obj.modifiers.new('Edge highlight', 'BEVEL')
        mod.width = width
        mod.segments = 4
        obj.modifiers.new('Face normals', 'WEIGHTED_NORMAL')
    return obj


def box(name, loc, dims, mat, edge=.018):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return bevel(move_to_set(obj, name, mat), edge)


def cylinder(name, loc, rad, depth, mat, edge=.012):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=rad, depth=depth, location=loc)
    obj = move_to_set(bpy.context.object, name, mat)
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return bevel(obj, edge)


def link_between(name, a, b, width, depth, mat):
    a, b = Vector(a), Vector(b)
    obj = box(name, (a+b)/2, (width, depth, (b-a).length), mat, .045)
    obj.rotation_euler = (b-a).to_track_quat('Z', 'Y').to_euler()
    return obj


def tube(name, coords, radius, mat):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    data.resolution_u = 24
    data.bevel_depth = radius
    data.bevel_resolution = 5
    data.use_fill_caps = True
    spline = data.splines.new('BEZIER')
    spline.bezier_points.add(len(coords)-1)
    for point, coord in zip(spline.bezier_points, coords):
        point.co = coord
        point.handle_left_type = point.handle_right_type = 'AUTO'
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    data.materials.append(mat)
    return obj


def rounded_loop(width, height, radius):
    offsets = ((1,1,0), (-1,1,90), (-1,-1,180), (1,-1,270))
    return [(sx*(width/2-radius)+radius*math.cos(math.radians(angle+i*7.5)),
             sz*(height/2-radius)+radius*math.sin(math.radians(angle+i*7.5)))
            for sx, sz, angle in offsets for i in range(13)]


def slab(name, profiles, mat, parent):
    rings = [rounded_loop(w,h,r) for w,h,r,_ in profiles]
    verts = [(a,d,b) for (w,h,r,d),ring in zip(profiles,rings) for a,b in ring]
    n = len(rings[0])
    faces = [tuple(range(n-1,-1,-1))]
    faces += [(i*n+j, i*n+(j+1)%n, (i+1)*n+(j+1)%n, (i+1)*n+j)
              for i in range(len(rings)-1) for j in range(n)]
    faces.append(tuple(range((len(rings)-1)*n,len(rings)*n)))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.parent = parent
    mesh.materials.append(mat)
    for face in list(mesh.polygons)[1:-1]:
        face.use_smooth = True
    return obj


# The original packed photographic veneers stay available when the scene moves machines.
deskwood = bpy.data.materials['shelfw'].copy()
deskwood.name = 'Secondary desk | oiled American walnut'
hue = next(n for n in deskwood.node_tree.nodes if n.type == 'HUE_SAT')
for link in list(hue.inputs['Value'].links):
    deskwood.node_tree.links.remove(link)
hue.inputs['Value'].default_value = 1.13
finish = deskwood.node_tree.nodes.new('ShaderNodeMixRGB')
finish.blend_type = 'MULTIPLY'
finish.inputs[0].default_value = .75
finish.inputs[2].default_value = (1.0,.73,.52,1)
deskwood.node_tree.links.new(hue.outputs['Color'],finish.inputs[1])
deskwood.node_tree.links.new(finish.outputs[0],deskwood.node_tree.nodes.get('Principled BSDF').inputs['Base Color'])
deskwood.node_tree.nodes.get('Principled BSDF').inputs['Coat Weight'].default_value = .09
upright_wood = bpy.data.materials['shelfv']
iron = material('Powder coated graphite', (.055,.052,.049), .49, .28, .009)
alum = material('Anodized Space Black', (.116,.118,.12), .38,.78,.0012)
folio = material('Used charcoal folio with fine grain', (.051,.054,.056),.66,0,.006)
rubber = material('Soft graphite elastomer', (.024,.025,.027),.66,0,.003)
cord = material('Charcoal woven cable jacket', (.047,.045,.043),.65,0,.004)
brass = material('Blackened brass', (.28,.19,.095),.33,.75,.001)
linen = material('Taupe linen', (.33,.285,.23), .85,0,.014)
paint = bpy.data.materials['plaster']

# A standalone writing desk with a slim solid top and a suspended drawer.
box('Oiled desktop with eased edges', (x,y,top-.15), (9.25,5.55,.30), deskwood, .055)
box('Front underside undercut', (x,y-.21,top-.335),(8.87,4.75,.085),deskwood,.028)
for dx in (-3.95,3.95):
    for dy in (-2.15,2.15):
        a = (x+dx*1.024,y+dy*1.04,floor+.05)
        b = (x+dx,y+dy,top-.30)
        link_between('Splayed rectangular desk leg',a,b,.38,.47,iron)
        box('Desk leg glide',(a[0],a[1],floor+.028),(.39,.49,.055),rubber,.012)
    link_between('Welded side rail',(x+dx,y-2.15,top-.49),(x+dx,y+2.15,top-.49),.30,.23,iron)
box('Rear drawer support',(x,y+2.25,top-.59),(7.85,.21,.31),iron,.022)
drawer_x = x-2.50
drawer_face_y = y-2.67
drawer_z = top-.83
drawer_inside = bpy.data.materials['shelfw']
rail_metal = material('Dark zinc drawer runners',(.115,.111,.102),.61,.58,.002)
pull_metal = material('Satin aged bronze drawer pull',(.20,.145,.084),.38,.73,.0015)
screw_metal = material('Blackened steel screw heads',(.081,.077,.070),.47,.78)
for side in (-1,1):
    dx = drawer_x + side * 1.29
    box('Drawer cabinet cheek',(dx,y-1.03,drawer_z),(.17,2.88,.79),deskwood,.024)
    box('Exposed fixed slide profile',(dx-side*.091,y-1.06,drawer_z-.11),(.07,2.61,.192),rail_metal,.017)
    box('Drawer side wall',(drawer_x+side*1.155,y-1.43,drawer_z-.06),
        (.129,2.37,.48),drawer_inside,.023)
    for yy in (y-2.19,y-1.05,y-.08):
        cyl=cylinder('Drawer-slide fastener',(dx-side*.13,yy,drawer_z-.11),.023,.017,screw_metal,.004)
        cyl.rotation_euler[1]=math.pi/2
box('Drawer lower dust panel',(drawer_x,y-1.03,drawer_z-.43),(2.72,2.88,.12),deskwood,.029)
box('Drawer dark back wall',(drawer_x,y+.39,drawer_z),(2.62,.12,.78),drawer_inside,.016)
box('Inset drawer birch bottom',(drawer_x,y-1.39,drawer_z-.31),(2.28,2.34,.098),drawer_inside,.021)
box('Rear wall of the drawer tray',(drawer_x,y-.26,drawer_z-.067),(2.30,.114,.47),drawer_inside,.018)
box('Black interior behind upper reveal',(drawer_x,drawer_face_y+.23,drawer_z+.345),
    (2.35,.13,.20),iron,.007)
box('Solid walnut slab drawer front',(drawer_x,drawer_face_y,drawer_z),
    (2.42,.162,.654),deskwood,.019)
# The grip is a single rounded casting, with visible clearance and two mount points.
pull_z=drawer_z+.035
for xx in (drawer_x-.525,drawer_x+.525):
    fitting=cylinder('Bronze pull rosette',(xx,drawer_face_y-.083,pull_z),.086,.041,pull_metal,.012)
    fitting.rotation_euler[0]=math.pi/2
    screw=cylinder('Mounting stud below the grip',(xx,drawer_face_y-.107,pull_z-.041),
                   .024,.012,screw_metal,.004)
    screw.rotation_euler[0]=math.pi/2
grip_points=[(drawer_x+dx,drawer_face_y+dy,pull_z)
             for dx,dy in [(-.525,-.091),(-.53,-.17),(-.497,-.275),(-.364,-.327),
                           (0,-.338),(.364,-.327),(.497,-.275),(.53,-.17),(.525,-.091)]]
tube('Rounded bronze drawer grip',grip_points,.053,pull_metal)

# Storage aligns with the back wall, beyond the existing shelves.
cab = 23.15
box('Wardrobe plinth',(cab,13.25,floor+.43),(7.80,5.32,.86),iron,.04)
box('Wardrobe carcass',(cab,13.43,2.72),(8.18,5.75,18.86),upright_wood,.055)
for dx in (-1.995,1.995):
    box('Recess around wardrobe leaf',(cab+dx,10.52,2.73),(3.97,.10,18.23),iron,.02)
    box('Vertical-grain wardrobe leaf',(cab+dx,10.40,2.73),(3.915,.17,18.17),upright_wood,.034)
for dx in (-.27,.27):
    for dz in (-.64,.64):
        cylinder('Wardrobe handle standoff',(cab+dx,10.24,2.0+dz),.042,.16,brass).rotation_euler[0]=math.pi/2
    cylinder('Wardrobe pull',(cab+dx,10.15,2.0),.035,1.39,brass)
# A linen curtain on a rod between the bookcase and the wardrobe. Its folds come from a cloth
# simulation at real scale (curtain_sim.py -> tex/curtain-drape.npz); 1 scene unit = 10 cm.
import numpy as np
drape = np.load(base_dir/'tex'/'curtain-drape.npz')
rod_x0, rod_y, rod_unit = 13.40, 15.35, 10.0
def curtain_point(local):
    return (rod_x0+rod_unit*local[0], rod_y+rod_unit*local[1], floor+rod_unit*local[2])
curtain_mesh = bpy.data.meshes.new('Curtain drape')
curtain_mesh.from_pydata([curtain_point(p) for p in drape['co'].tolist()], [],
                         drape['faces'].tolist())
curtain_mesh.update()
curtain_uv = curtain_mesh.uv_layers.new(name='UVMap')
fabric_uv = drape['uv']
for loop in curtain_mesh.loops:
    curtain_uv.data[loop.index].uv = fabric_uv[loop.vertex_index]
for face in curtain_mesh.polygons:
    face.use_smooth = True
curtain_obj = bpy.data.objects.new('Full-height linen curtain', curtain_mesh)
collection.objects.link(curtain_obj)
curtain_obj.modifiers.new('Fabric thickness','SOLIDIFY').thickness = .007
curtain_obj.modifiers['Fabric thickness'].offset = 0
curtain_obj.modifiers.new('Smooth folds','SUBSURF').levels = 1
curtain_obj.modifiers['Smooth folds'].render_levels = 2

curtain = bpy.data.materials.new('Warm grey linen curtain')
curtain.use_nodes = True
cn, cl = curtain.node_tree.nodes, curtain.node_tree.links
cn.clear()
linen_dir = base_dir/'room-assets'/'rough_linen'/'textures'
def linen_map(kind, colorspace):
    node = cn.new('ShaderNodeTexImage')
    node.image = bpy.data.images.load(str(linen_dir/f'rough_linen_{kind}_2k.jpg'))
    node.image.colorspace_settings.name = colorspace
    node.image.pack()
    cl.new(weave_scale.outputs[0], node.inputs['Vector'])
    return node
uvn = cn.new('ShaderNodeTexCoord')
weave_scale = cn.new('ShaderNodeMapping')
# Scanned tile is 27.1 cm square; the flat fabric is 120 x 239.2 cm.
weave_scale.inputs['Scale'].default_value = (120/27.1, 239.2/27.1, 1)
cl.new(uvn.outputs['UV'], weave_scale.inputs['Vector'])
diff = linen_map('diff', 'sRGB')
rough = linen_map('rough', 'Non-Color')
normal_map = linen_map('nor_gl', 'Non-Color')
# The scan is blue linen: keep only its yarn-to-yarn light variation and dye it warm grey.
lum = cn.new('ShaderNodeRGBToBW')
cl.new(diff.outputs['Color'], lum.inputs['Color'])
yarn = cn.new('ShaderNodeMath'); yarn.operation = 'DIVIDE'
yarn.inputs[1].default_value = .393          # mean scan luminance (167/255) in linear terms
cl.new(lum.outputs['Val'], yarn.inputs[0])
# Slubs and slightly uneven dye over a few centimetres.
slub = cn.new('ShaderNodeTexNoise')
slub.inputs['Scale'].default_value = 3.0
slub.inputs['Detail'].default_value = 6
cl.new(uvn.outputs['UV'], slub.inputs['Vector'])
slub_mix = cn.new('ShaderNodeMapRange')
slub_mix.inputs['To Min'].default_value = .93
slub_mix.inputs['To Max'].default_value = 1.06
cl.new(slub.outputs['Fac'], slub_mix.inputs['Value'])
tone = cn.new('ShaderNodeMath'); tone.operation = 'MULTIPLY'
cl.new(yarn.outputs[0], tone.inputs[0]); cl.new(slub_mix.outputs['Result'], tone.inputs[1])
scale_color = cn.new('ShaderNodeVectorMath'); scale_color.operation = 'SCALE'
scale_color.inputs[0].default_value = (.228,.197,.158)
cl.new(tone.outputs[0], scale_color.inputs['Scale'])
fabric = cn.new('ShaderNodeBsdfPrincipled')
cl.new(scale_color.outputs['Vector'], fabric.inputs['Base Color'])
rough_range = cn.new('ShaderNodeMapRange')
rough_range.inputs['To Min'].default_value = .78
rough_range.inputs['To Max'].default_value = .95
cl.new(rough.outputs['Color'], rough_range.inputs['Value'])
cl.new(rough_range.outputs['Result'], fabric.inputs['Roughness'])
nmap = cn.new('ShaderNodeNormalMap')
nmap.inputs['Strength'].default_value = .85
cl.new(normal_map.outputs['Color'], nmap.inputs['Color'])
cl.new(nmap.outputs['Normal'], fabric.inputs['Normal'])
fabric.inputs['Sheen Weight'].default_value = .45
fabric.inputs['Sheen Roughness'].default_value = .42
fabric.inputs['Sheen Tint'].default_value = (.95,.93,.9,1)
fabric.inputs['Specular IOR Level'].default_value = .32
# Thin linen lets some light through: room light glows through single layers, not through folds.
through = cn.new('ShaderNodeBsdfTranslucent')
cl.new(scale_color.outputs['Vector'], through.inputs['Color'])
cl.new(nmap.outputs['Normal'], through.inputs['Normal'])
woven = cn.new('ShaderNodeMixShader')
woven.inputs[0].default_value = .16
cl.new(fabric.outputs[0], woven.inputs[1]); cl.new(through.outputs[0], woven.inputs[2])
out_node = cn.new('ShaderNodeOutputMaterial')
cl.new(woven.outputs[0], out_node.inputs['Surface'])
curtain_mesh.materials.append(curtain)

# 20 mm rod in pole sockets on the bookcase and wardrobe sides, with ring clips.
rod_metal = material('Matte black steel curtain rod',(.032,.031,.030),.42,.85,.001)
rod_z = floor+rod_unit*2.462
rod = cylinder('Curtain rod',((13.30+19.06)/2,rod_y,rod_z),.10,19.06-13.30,rod_metal,.004)
rod.rotation_euler[1] = math.pi/2
for sx, side in ((13.30,1),(19.06,-1)):
    socket = cylinder('Curtain rod socket',(sx+side*.03,rod_y,rod_z),.21,.06,rod_metal,.008)
    socket.rotation_euler[1] = math.pi/2
for cx in drape['clips'].tolist():
    wx = rod_x0+rod_unit*cx
    bpy.ops.mesh.primitive_torus_add(major_radius=.20,minor_radius=.024,major_segments=48,
                                     minor_segments=12,location=(wx,rod_y,rod_z-.08),
                                     rotation=(0,math.pi/2,0))
    move_to_set(bpy.context.object,'Curtain ring',rod_metal)
    bpy.context.object.data.polygons.foreach_set('use_smooth',[True]*len(bpy.context.object.data.polygons))
    tube('Curtain ring eyelet',[(wx,rod_y,rod_z-.28),(wx,rod_y,rod_z-.33),(wx,rod_y,rod_z-.40)],.014,rod_metal)
    box('Curtain clip jaw',(wx,rod_y,floor+rod_unit*2.392+.12),(.13,.07,.20),rod_metal,.012)
window_frame = material('Window frame warm off-white',(.43,.41,.36),.57,.05,.005)
for wx in (13.39,18.70):
    box('Window upright reveal',(wx,15.86,4.38),(.22,.17,12.0),window_frame,.027)
box('Window lower reveal',(16.045,15.83,-1.66),(5.48,.18,.24),window_frame,.04)
box('Window upper reveal',(16.045,15.84,10.37),(5.48,.18,.27),window_frame,.024)
box('Room skirting', (21.95,16.29,floor+.31),(17.2,.24,.62),paint,.035)
box('Room return wall',(27.4,3.1,6.1),(.25,26.8,27.4),paint,.015)
box('Return wall skirting',(27.18,3.1,floor+.31),(.21,26.6,.62),paint,.033)

# Tablet dimensions are 281.6 × 215.5 × 5.1 mm in landscape orientation.
tablet = bpy.data.objects.new('iPad Pro 13-inch',None)
collection.objects.link(tablet)
tablet.location = (x+.15,y-.06,top+1.105)
tablet.rotation_euler = (math.radians(-15),0,math.radians(-7))
body = slab('Anodized unibody',
            [(2.797,2.136,.151,.026),(2.816,2.155,.160,.016),
             (2.816,2.155,.160,-.015),(2.801,2.140,.153,-.024)],alum,tablet)
# Inherit the proven laptop screen response, including the dark rim and off-axis dimming.
glass = bpy.data.materials['lscreen'].copy()
glass.name = 'Continuous anti-reflective cover glass'
shaders = glass.node_tree
nodes = shaders.nodes
links = shaders.links
bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
bsdf.inputs['Specular IOR Level'].default_value = .21
for link in list(bsdf.inputs['Base Color'].links):
    links.remove(link)
bsdf.inputs['Base Color'].default_value = (.006,.007,.008,1)
for node in nodes:
    if node.type != 'MAP_RANGE':
        continue
    origin = node.inputs['Value'].links
    if origin and origin[0].from_node.type == 'LAYER_WEIGHT':
        node.inputs['To Min'].default_value = .47
        node.inputs['To Max'].default_value = .29

movie = next(n for n in nodes if n.type == 'TEX_IMAGE')
movie.name = 'Tablet playback'
movie.extension = 'EXTEND'
# Full-frame 4:3 live browser capture maps directly to the active display.
coords = nodes.new('ShaderNodeTexCoord')
links.new(coords.outputs['UV'],movie.inputs['Vector'])

# The last few millimetres dim gradually where the OLED meets the black mask.
rim_shadow = nodes.new('ShaderNodeTexGradient')
rim_shadow.gradient_type = 'QUADRATIC_SPHERE'
centered = nodes.new('ShaderNodeVectorMath')
centered.operation = 'SUBTRACT'
centered.inputs[1].default_value = (.5,.5,0)
links.new(coords.outputs['UV'],centered.inputs[0])
links.new(centered.outputs['Vector'],rim_shadow.inputs['Vector'])
edge_softness = nodes.new('ShaderNodeMapRange')
edge_softness.inputs['From Min'].default_value = .10
edge_softness.inputs['From Max'].default_value = .20
edge_softness.inputs['To Min'].default_value = .79
edge_softness.inputs['To Max'].default_value = 1.0
links.new(rim_shadow.outputs['Fac'],edge_softness.inputs['Value'])
emission = bsdf.inputs['Emission Strength']
existing = emission.links[0].from_socket
dimmer = nodes.new('ShaderNodeMath')
dimmer.operation = 'MULTIPLY'
links.new(existing,dimmer.inputs[0])
links.new(edge_softness.outputs[0],dimmer.inputs[1])
links.new(dimmer.outputs[0],emission)

border = glass.copy()
border.name = 'Printed black mask beneath the same cover glass'
border_bsdf = next(n for n in border.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
for link in list(border_bsdf.inputs['Emission Strength'].links):
    border.node_tree.links.remove(link)
border_bsdf.inputs['Emission Strength'].default_value = 0
# The border and the active panel share the same surface depth.
outer = rounded_loop(2.799,2.138,.150)
display_width = 2.641
display_height = display_width * 3/4
inner = rounded_loop(display_width,display_height,.077)
count = len(outer)
vertices = [(a,-.026,b) for a,b in inner+outer]
indices = [tuple(range(count))]
indices += [(i,i+count,(i+1)%count+count,(i+1)%count) for i in range(count)]
mesh = bpy.data.meshes.new('Rounded panel and mask')
mesh.from_pydata(vertices,[],indices)
mesh.update()
panel = bpy.data.objects.new('Flush OLED and rounded bezel',mesh)
collection.objects.link(panel)
panel.parent = tablet
mesh.materials.append(glass)
mesh.materials.append(border)
for face in list(mesh.polygons)[1:]:
    face.material_index = 1
uv = mesh.uv_layers.new(name='Display UV')
for loop in mesh.loops:
    a, _, b = mesh.vertices[loop.vertex_index].co
    uv.data[loop.index].uv = (a/display_width+.5,b/display_height+.5)

bpy.context.view_layer.update()
def fitted(obj, position):
    obj.parent=tablet
    obj.location=position
    return obj

fitted(box('FaceTime sensor under glass',(0,0,0),(.043,.003,.043),rubber,.019),(0,-.027,1.033))
fitted(box('Volume up',(0,0,0),(.105,.021,.016),alum,.005),(-1.14,0,1.078))
fitted(box('Volume down',(0,0,0),(.105,.021,.016),alum,.005),(-1.005,0,1.078))
for side in (-1,1):
    for i in range(12):
        fitted(box('Speaker grille aperture',(0,0,0),(.002,.023,.010),rubber,.001),
               (side*1.408,.005,.56+i*.021))
usb_position = (1.409,0,0)
fitted(box('USB-C port gasket',(0,0,0),(.003,.029,.096),rubber,.002),usb_position)
fitted(box('USB-C plated connector',(0,0,0),(.057,.019,.075),alum,.005),(1.434,0,0))
fitted(box('USB-C moulded plug',(0,0,0),(.127,.055,.104),rubber,.018),(1.51,0,0))
fitted(box('Connector strain relief',(0,0,0),(.064,.039,.058),cord,.009),(1.598,0,0))

# Three thin panels fold behind the tablet into a low, everyday folio stand.
fitted(slab('Folio back shell',
            [(2.787,2.126,.15,.051),(2.804,2.142,.157,.043),
             (2.804,2.142,.157,.025)],folio,tablet),(0,0,0))
yaw = tablet.rotation_euler.z
folio_basis = Matrix.Translation(Vector((tablet.location.x,tablet.location.y,top))) @ Matrix.Rotation(yaw,4,'Z')
def folded_leaf(name, a, b, width):
    a, b = (folio_basis @ Vector((0,*point)) for point in (a,b))
    obj = link_between(name,a,b,width,.038,folio)
    direction = (b-a).normalized()
    local_x = Vector((math.cos(yaw),math.sin(yaw),0))
    local_y = direction.cross(local_x)
    obj.rotation_euler = Matrix((local_x,local_y,direction)).transposed().to_euler()
    return obj

contact = (-.28,.020)
heel = (.99,.020)
fold = (.12,1.09)
folded_leaf('Folio bottom panel',contact,heel,2.68)
folded_leaf('Folio rear panel',heel,fold,2.68)
folded_leaf('Folio front return',fold,contact,2.68)
for label, point in [('lower',contact),('rear',heel),('upper',fold)]:
    py,pz=point
    a=folio_basis@Vector((-1.33,py,pz))
    b=folio_basis@Vector((1.33,py,pz))
    tube('Folio fabric crease '+label,[a,b],.014,rubber)

bpy.context.view_layer.update()
plug = tablet.matrix_world @ Vector((1.63,0,0))
relief = tablet.matrix_world @ Vector((1.76,0,-.017))
tube('USB-C cable with tabletop slack',[plug,relief,(x+2.15,y-.06,top+.87),
    (x+2.26,y-.27,top+.37),(x+2.57,y-.56,top+.052),(x+3.22,y-.33,top+.020),
    (x+3.61,y+.58,top+.022),(x+3.53,y+2.45,top+.023),
    (x+3.70,y+2.83,top-.07),(x+3.71,y+2.96,top-.52),
    (x+3.46,y+2.67,top-.99),(x+3.51,y+2.62,top-1.42)],.018,cord)

# Place independently textured, worn CC0 props using their real dimensions.
def import_prop(asset, select, pivot, destination, scale, angle):
    directory = base_dir/'room-assets'/asset
    asset_file = directory/(asset+'_1k.blend')
    if not asset_file.exists():
        raise FileNotFoundError(asset_file)
    old_images = set(bpy.data.images)
    with bpy.data.libraries.load(str(asset_file), link=False) as (source, loaded):
        loaded.objects = list(source.objects)
    imported = [obj for obj in loaded.objects if obj is not None]
    for obj in imported:
        collection.objects.link(obj)
    bpy.context.view_layer.update()
    transform = (Matrix.Translation(Vector(destination)) @
                 Matrix.Rotation(math.radians(angle), 4, 'Z') @
                 Matrix.Scale(scale, 4) @ Matrix.Translation(-Vector(pivot)))
    graph = bpy.context.evaluated_depsgraph_get()
    for original in imported:
        if original.type != 'MESH' or not select(original.name):
            continue
        evaluated = original.evaluated_get(graph)
        matrix = evaluated.matrix_world.copy()
        model = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=graph)
        obj = bpy.data.objects.new('Room prop | '+original.name, model)
        collection.objects.link(obj)
        obj.matrix_world = transform @ matrix
    for obj in imported:
        bpy.data.objects.remove(obj, do_unlink=True)
    for image in set(bpy.data.images)-old_images:
        if image.source != 'FILE':
            continue
        filename = image.filepath.replace(chr(92),'/').rsplit('/',1)[-1]
        path = directory/'textures'/filename
        if not path.is_file():
            raise FileNotFoundError(path)
        image.filepath = str(path)
        color_space = image.colorspace_settings.name
        image.reload()
        image.colorspace_settings.name = color_space
        image.pack()
    return transform


chair_xy = (23.90,-.36)
import_prop('plastic_monobloc_chair_01',lambda n:n.startswith('plastic_monobloc_chair_01'),
            (0,0,0),(*chair_xy,floor),9.3,0)
# Pedia school exercise book: 16.5 x 21.5 cm soft green cover, 48 thin leaves.
# This is an open, folded booklet with a center seam and two wire staples.
book_width=3.30
book_length=2.15
book_angle=math.radians(-11+float(os.environ.get('PEDIA_TURN','0')))
book_matrix=Matrix.Translation(Vector((13.41,.16,top+.003))) @ Matrix.Rotation(book_angle,4,'Z')
cover=material('Pedia green marbled card cover',(.27,.38,.151),.68,0,.002)
cvnt=cover.node_tree
cvn,cvl=cvnt.nodes,cvnt.links
cc=cvn.new('ShaderNodeTexCoord')
marble=cvn.new('ShaderNodeTexNoise')
marble.inputs['Scale'].default_value=29
marble.inputs['Detail'].default_value=4.1
marble.inputs['Roughness'].default_value=.74
cvl.new(cc.outputs['Object'],marble.inputs['Vector'])
green=cvn.new('ShaderNodeValToRGB')
green.color_ramp.elements[0].color=(.20,.294,.115,1)
green.color_ramp.elements[1].color=(.45,.55,.267,1)
green.color_ramp.elements[0].position=.14
green.color_ramp.elements[1].position=.88
cvl.new(marble.outputs['Fac'],green.inputs['Fac'])
cvl.new(green.outputs['Color'],cvn.get('Principled BSDF').inputs['Base Color'])

paper=material('Thin school notebook paper',(.76,.747,.705),.76,0,.0007)
pn,pl=paper.node_tree.nodes,paper.node_tree.links
coords=pn.new('ShaderNodeTexCoord')
split=pn.new('ShaderNodeSeparateXYZ')
pl.new(coords.outputs['UV'],split.inputs[0])
def math_node(operation,first,second):
    node=pn.new('ShaderNodeMath')
    node.operation=operation
    for i,value in enumerate((first,second)):
        if isinstance(value,(float,int)):
            node.inputs[i].default_value=value
        else:
            pl.new(value,node.inputs[i])
    return node.outputs[0]
def paper_line(axis,interval,width):
    phase=math_node('FLOORED_MODULO',math_node('ADD',axis,interval/2),interval)
    return math_node('LESS_THAN',math_node('ABSOLUTE',math_node('SUBTRACT',phase,interval/2),0),width)
def ink_overlay(background,color,opacity):
    node=pn.new('ShaderNodeMixRGB')
    if isinstance(background,tuple):
        node.inputs[1].default_value=background
    else:
        pl.new(background,node.inputs[1])
    node.inputs[2].default_value=(*color,1)
    pl.new(opacity,node.inputs[0])
    return node.outputs[0]

# French school ruling is in physical units: 8 mm main grid, 2 mm guides.
local_x=math_node('MULTIPLY',split.outputs['X'],book_width)
local_y=math_node('MULTIPLY',split.outputs['Y'],book_length)
page_x=math_node('FLOORED_MODULO',local_x,book_width/2)
xmask=math_node('MULTIPLY',math_node('GREATER_THAN',page_x,.104),math_node('LESS_THAN',page_x,1.56))
ymask=math_node('MULTIPLY',math_node('GREATER_THAN',local_y,.137),math_node('LESS_THAN',local_y,2.012))
printed=math_node('MULTIPLY',xmask,ymask)
thin_blue=paper_line(local_y,.020,.00058)
heavy_blue=math_node('MAXIMUM',paper_line(local_y,.080,.0009),paper_line(page_x,.080,.00054))
margin=math_node('LESS_THAN',math_node('ABSOLUTE',math_node('SUBTRACT',page_x,.217),0),.00130)
base=(.77,.756,.712,1)
ink=ink_overlay(base,(.315,.414,.527),math_node('MULTIPLY',math_node('MULTIPLY',thin_blue,printed),.28))
ink=ink_overlay(ink,(.289,.322,.456),math_node('MULTIPLY',math_node('MULTIPLY',heavy_blue,printed),.44))
ink=ink_overlay(ink,(.61,.288,.312),math_node('MULTIPLY',math_node('MULTIPLY',margin,ymask),.63))
# Pupil's ballpoint homework (pedia_handwriting.py) laid over the printed ruling.
writing=pn.new('ShaderNodeTexImage')
writing.image=bpy.data.images.load(str(base_dir/'tex'/'pedia-handwriting.png'))
writing.image.pack()
writing.interpolation='Cubic'
pl.new(coords.outputs['UV'],writing.inputs['Vector'])
written=pn.new('ShaderNodeMixRGB')
pl.new(writing.outputs['Alpha'],written.inputs[0])
pl.new(ink,written.inputs[1])
pl.new(writing.outputs['Color'],written.inputs[2])
pl.new(written.outputs[0],pn.get('Principled BSDF').inputs['Base Color'])
# Ballpoint paste is slightly glossier than the uncoated paper.
gloss=pn.new('ShaderNodeMapRange')
pl.new(writing.outputs['Alpha'],gloss.inputs['Value'])
gloss.inputs['To Min'].default_value=.76
gloss.inputs['To Max'].default_value=.50
pl.new(gloss.outputs['Result'],pn.get('Principled BSDF').inputs['Roughness'])
paper_edges=[material(f'Page edge off-white variation {i+1}',(v,v*.984,v*.936),.81,0,.0006)
             for i,v in enumerate((.73,.75,.76,.74,.77))]
wire=material('Dull zinc of the two small binding staples',(.37,.37,.35),.46,.68)


def open_book_surface(u,v,leaf):
    # An open saddle-stitched exercise book: the sheets dip DOWN into the stapled fold and
    # bulge up 2-4 cm either side of it, then lie nearly flat toward the outer edges.
    xx=(u-.5)*book_width
    yy=(v-.5)*book_length
    d=abs(xx)                     # distance from the fold (1 unit = 10 cm)
    t=abs(2*u-1)
    along=.82+.18*math.sin(v*math.pi)
    if leaf<0:
        crest=.012*(d/.34)*math.exp(1-d/.34)
        depth=.0018+crest*along+.006*t**5
        depth+=.020*u**18*(1-v)**14
        depth+=.0035*(1-u)**16*v**18
    else:
        w=.30+.10*leaf/23                       # upper sheets bow out further from the fold
        lift=(.020+.040*leaf/23)*(d/w)*math.exp(1-d/w)
        depth=.0042+leaf*.00092*(.55+.45*min(d/.12,1))+lift*along
        depth+=.009*t**6                         # outer edges relax upward a little
        depth+=(.026+.022*leaf/23)*u**18*(1-v)**14   # the corner the pupil keeps turning
        depth+=.0009*math.sin(8*v+11*u+leaf*.4)+.0004*math.cos(21*v+leaf*.22)
        xx*=.979+.007*leaf/23                    # creep: the centre sheets stick out at the fore-edge
        yy*=.978
        yy+=.0040*math.sin(leaf*1.97)*t
    return book_matrix@Vector((xx,yy,depth))


def book_layer(name,leaf,mat,thickness):
    cols,rows=(62,44) if leaf in (-1,23) else (30,19)
    vertices=[open_book_surface(i/cols,j/rows,leaf) for j in range(rows+1) for i in range(cols+1)]
    quads=[(k,k+1,k+cols+2,k+cols+1)
           for j in range(rows) for i in range(cols) for k in (j*(cols+1)+i,)]
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],quads)
    mesh.update()
    ob=bpy.data.objects.new(name,mesh)
    collection.objects.link(ob)
    mesh.materials.append(mat)
    uv=mesh.uv_layers.new()
    for loop in mesh.loops:
        j,i=divmod(loop.vertex_index,cols+1)
        uv.data[loop.index].uv=(i/cols,j/rows)
    for polygon in mesh.polygons:
        polygon.use_smooth=True
    solid=ob.modifiers.new('Card' if leaf<0 else 'Thin paper edge','SOLIDIFY')
    solid.thickness=thickness
    solid.offset=-1
    return ob


book_layer('Soft marbled green Pedia front and back cover',-1,cover,.0036)
for leaf in range(23):
    book_layer(f'Folded school book paper {leaf+1:02}',leaf,paper_edges[leaf%5],.00084)
book_layer('Open Pedia pages with French school ruling',23,paper,.00087)
# Inside the centre spread a staple shows as two clinched legs lying flat in the fold.
for center in (.244,.754):
    for leg in (-1,1):
        staple_points=[open_book_surface(.5,center+leg*dv,23)+Vector((0,0,.0044))
                       for dv in (.0025,.009,.0155)]
        tube('Clinched staple leg in the center fold',staple_points,.0040,wire)

import_prop('stationery_supplies',lambda n:n.endswith('_pen_blue'),(-.065,0,.029),
            (14.12,2.06,top+.004),10,22)
import_prop('stationery_supplies',lambda n:n.endswith('_pencil_used'),(-.065,0,-.066),
            (15.48,-.56,top+.004),10,77)

# Preview the notebook with broad indirect room light and no desk lamp.
window_source=bpy.data.lights.new('Low reflected light from the near side of the room','AREA')
window_source.shape='RECTANGLE'
window_source.size=7.5
window_source.size_y=9.0
window_source.energy=60     # only a faint fill now; the ceiling panel below shapes the desk
window_source.color=(1,.962,.905)
window_light=bpy.data.objects.new('Low reflected light from the near side of the room',window_source)
collection.objects.link(window_light)
window_light.location=(16.9,-8.5,8.6)
window_light.rotation_euler=(Vector((15.0,1.3,.2))-window_light.location).to_track_quat('-Z','Y').to_euler()
# Motivated overhead light: a 40 cm ceiling panel above and just behind the second desk, so the
# page curve, pen and notebook edge cast soft real shadows instead of being lit from the camera.
ceiling_panel=bpy.data.lights.new('Ceiling panel above the second desk','AREA')
ceiling_panel.shape='RECTANGLE'
ceiling_panel.size=ceiling_panel.size_y=4.0
ceiling_panel.energy=900
ceiling_panel.color=(1,.95,.88)
ceiling_light=bpy.data.objects.new('Ceiling panel above the second desk',ceiling_panel)
collection.objects.link(ceiling_light)
ceiling_light.location=(15.5,4.5,19.5)
ceiling_light.rotation_euler=(Vector((14.5,.5,-.3))-ceiling_light.location).to_track_quat('-Z','Y').to_euler()

# Dust is sparse and concentrated near the back edge and feet, away from hand contact.
rng = random.Random(142)
dust = material('Muted warm dust fibres',(.26,.23,.195),.96)
dust_vertices, dust_faces = [], []
for i in range(145):
    px=x+rng.uniform(-4.4,4.4)
    py=y+rng.uniform(1.05,2.64)
    radius=rng.uniform(.0013,.006)
    heading=rng.uniform(0,math.tau)
    base=len(dust_vertices)
    d=Vector((math.cos(heading)*radius,math.sin(heading)*radius,0))
    q=Vector((-d.y*.3,d.x*.3,0))
    center=Vector((px,py,top+.002))
    dust_vertices.extend([center-d-q,center+d-q,center+d+q,center-d+q])
    dust_faces.append((base,base+1,base+2,base+3))
dust_mesh=bpy.data.meshes.new('Tabletop dust flecks')
dust_mesh.from_pydata(dust_vertices,[],dust_faces)
dust_mesh.update()
dust_obj=bpy.data.objects.new('Subtle settled dust',dust_mesh)
collection.objects.link(dust_obj)
dust_mesh.materials.append(dust)

# Continue the existing take with a pause, a pan, and a short push-in.
cam=scene.camera
scene.frame_set(648)
previous=cam.rotation_euler.copy()
for frame, location, aim, lens, fstop, roll in [
    (681,(-1.53,-10.02,4.00),(1.55,.05,1.05),40,1.08,0),
    (729,(1.40,-10.52,4.08),(6.55,1.15,1.07),37,1.6,-.011),
    (776,(6.90,-10.08,4.28),(13.60,1.90,1.65),36,1.85,.009),
    (825,(12.40,-13.10,4.90),(19.31,1.35,.65),29,2.0,.006),
    (875,(16.12,-8.21,3.61),(16.38,1.54,.94),36,2.0,-.006),
    (931,(17.64,-5.95,3.41),(16.08,1.49,.96),39,2.15,-.003),
    (960,(17.83,-5.69,3.29),(16.12,1.51,1.00),39,2.15,0),
]:
    cam.location=location
    direction=Vector(aim)-cam.location
    rot=direction.to_track_quat('-Z','Y').to_euler('XYZ',previous)
    rot.z+=roll
    cam.rotation_euler=rot
    previous=rot
    cam.data.lens=lens
    cam.data.dof.focus_distance=direction.length
    cam.data.dof.aperture_fstop=fstop
    cam.keyframe_insert('location',frame=frame)
    cam.keyframe_insert('rotation_euler',frame=frame)
    cam.data.keyframe_insert('lens',frame=frame)
    cam.data.dof.keyframe_insert('focus_distance',frame=frame)
    cam.data.dof.keyframe_insert('aperture_fstop',frame=frame)
scene.frame_set(648)
cam.data.lens=40
cam.data.keyframe_insert('lens',frame=648)
scene.frame_start=0
scene.frame_end=960

for node, filename, start, loop in [
    (movie, 'tablet.mp4', 776, False),
    (next(n for n in bpy.data.materials['lscreen'].node_tree.nodes if n.type=='TEX_IMAGE'), 'laptop.mp4', 0, False),
    (next(n for n in bpy.data.materials['pscreen'].node_tree.nodes if n.type=='TEX_IMAGE'), 'phone.mp4', 0, False),
]:
    path = base_dir / filename
    if not path.exists():
        continue
    image = bpy.data.images.load(str(path), check_existing=True)
    image.source = 'MOVIE'
    image.filepath = '//' + filename
    node.image = image
    node.image_user.frame_duration = image.frame_duration
    node.image_user.frame_start = start
    node.image_user.use_cyclic = loop
    node.image_user.use_auto_refresh = True

scene.frame_set(931)
# Materials, stationery, cable and display realism pass.
exec(compile(open(base_dir/'second_desk_realism.py').read(),'second_desk_realism.py','exec'),globals())
exec(compile(open(base_dir/'library_realism.py').read(),'library_realism.py','exec'),globals())
exec(compile(open(base_dir/'desk_layout.py').read(),'desk_layout.py','exec'),globals())
exec(compile(open(base_dir/'filmed_look.py').read(),'filmed_look.py','exec'),globals())
bpy.ops.wm.save_as_mainfile(filepath=str(base_dir/'room-tablet-v2.blend'),compress=True)

