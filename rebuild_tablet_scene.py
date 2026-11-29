import math
import random
from pathlib import Path

import bpy
import bmesh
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


def scan_surface(mat, asset, uv_scale, tint, normal_strength):
    """Apply a packed ambientCG surface in mesh UV space."""
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get('Principled BSDF')
    coords = nodes.new('ShaderNodeTexCoord')
    repeat = nodes.new('ShaderNodeVectorMath')
    repeat.operation = 'MULTIPLY'
    repeat.inputs[1].default_value = (*uv_scale,1)
    links.new(coords.outputs['UV'],repeat.inputs[0])

    def texture(kind, is_data):
        filename = f'{asset}_1K-JPG_{kind}.jpg'
        file = base_dir/'detail-textures'/asset/filename
        if not file.exists():
            raise FileNotFoundError(file)
        image = bpy.data.images.load(str(file),check_existing=True)
        image.colorspace_settings.name = 'Non-Color' if is_data else 'sRGB'
        image.pack()
        node = nodes.new('ShaderNodeTexImage')
        node.image = image
        links.new(repeat.outputs['Vector'],node.inputs['Vector'])
        return node

    color = texture('Color', False)
    tint_node = nodes.new('ShaderNodeMixRGB')
    tint_node.blend_type = 'MULTIPLY'
    tint_node.inputs[0].default_value = 1
    tint_node.inputs[2].default_value = (*tint,1)
    links.new(color.outputs['Color'],tint_node.inputs[1])
    links.new(tint_node.outputs[0],bsdf.inputs['Base Color'])
    rough = texture('Roughness', True)
    range_node = nodes.new('ShaderNodeMapRange')
    range_node.inputs['To Min'].default_value = .64
    range_node.inputs['To Max'].default_value = .92
    links.new(rough.outputs['Color'],range_node.inputs[0])
    links.new(range_node.outputs[0],bsdf.inputs['Roughness'])
    norm = texture('NormalGL', True)
    normal = nodes.new('ShaderNodeNormalMap')
    normal.inputs['Strength'].default_value = normal_strength
    links.new(norm.outputs['Color'],normal.inputs['Color'])
    links.new(normal.outputs[0],bsdf.inputs['Normal'])
    return tint_node.outputs[0], normal.outputs[0]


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
paper = material('Warm natural paper', (.61,.57,.49),.8,0,.002)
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
# A fabric panel softens the transition from the old bookcase to the wardrobe.
curtain = material('Warm grey woven curtain',(.228,.197,.158),.83,0,.015)
cbsdf = curtain.node_tree.nodes.get('Principled BSDF')
cbsdf.inputs['Sheen Weight'].default_value = .19
cols, rows = 110, 46
curtain_verts = []
for j in range(rows+1):
    v = j/rows
    for i in range(cols+1):
        u=i/cols
        fold = math.sin(u*math.tau*7.15 + .22*math.sin(v*3+u*4))
        smaller = math.sin(u*math.tau*14.3 -.65 + .1*math.sin(v*8))
        px=13.65 + 4.82*u + (.06*math.sin(v*5))*(2*u-1)
        py=15.40+(.16+.12*(1-v)**2)*fold+.045*smaller
        pz=floor+.33+24*v+.05*(1-v)**7*math.sin(u*47)
        curtain_verts.append((px,py,pz))
curtain_faces = [(j*(cols+1)+i, j*(cols+1)+i+1,(j+1)*(cols+1)+i+1,(j+1)*(cols+1)+i)
                 for j in range(rows) for i in range(cols)]
curtain_mesh=bpy.data.meshes.new('Curtain folds')
curtain_mesh.from_pydata(curtain_verts, [], curtain_faces)
curtain_mesh.update()
curtain_obj=bpy.data.objects.new('Full-height woven curtain',curtain_mesh)
collection.objects.link(curtain_obj)
curtain_mesh.materials.append(curtain)
for face in curtain_mesh.polygons:
    face.use_smooth=True
curtain_obj.modifiers.new('Cloth thickness','SOLIDIFY').thickness=.018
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
def remove_blank_notebook_block(mesh, source_matrix):
    """Keep the scanned case, rings, and dividers while replacing the paper block."""
    bm=bmesh.new()
    bm.from_mesh(mesh)
    visited=set()
    remove=[]
    matched=0
    for first in bm.verts:
        if first in visited:
            continue
        visited.add(first)
        pending=[first]
        component=[]
        while pending:
            vertex=pending.pop()
            component.append(vertex)
            for edge in vertex.link_edges:
                adjacent=edge.other_vert(vertex)
                if adjacent not in visited:
                    visited.add(adjacent)
                    pending.append(adjacent)
        if len(component)<100:
            continue
        points=[source_matrix@vertex.co for vertex in component]
        xs=[point.x for point in points]
        ys=[point.y for point in points]
        if .0005<min(xs)<.002 and .137<max(xs)<.14 and min(ys)<-.092 and max(ys)>.092:
            matched+=1
            remove.extend(component)
    if matched!=2:
        bm.free()
        raise RuntimeError(f'Expected two source paper meshes, found {matched}')
    bmesh.ops.delete(bm,geom=remove,context='VERTS')
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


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
        if asset=='binder_notebook':
            remove_blank_notebook_block(model,matrix)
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
notebook_center = (x-2.97,y-.24,top+.006)
book_transform=import_prop('binder_notebook',lambda n:n=='binder_notebook',(.025,0,-.002),
                           notebook_center,8.2,12)
import_prop('stationery_supplies',lambda n:n.endswith('_pen_blue'),(-.065,0,.029),
            (x-1.79,y+1.34,top+.004),10,22)
import_prop('stationery_supplies',lambda n:n.endswith('_pencil_used'),(-.065,0,-.066),
            (x-2.43,y-1.67,top+.004),10,-17)

# The original binder's hardware stays, with independently shaped leaves on the paper block.
rule_paper = material('Used ruled notepad paper scan',(.70,.66,.58),.83)
fiber_color, _ = scan_surface(rule_paper,'Paper003',(1.18,1.85),(.85,.81,.73),.20)
nt=rule_paper.node_tree
pn, pl = nt.nodes, nt.links
page_coords = pn.new('ShaderNodeTexCoord')
page_uv = pn.new('ShaderNodeSeparateXYZ')
pl.new(page_coords.outputs['UV'],page_uv.inputs[0])
repeat_rule = pn.new('ShaderNodeMath')
repeat_rule.operation='FLOORED_MODULO'
repeat_rule.inputs[1].default_value=1/23
pl.new(page_uv.outputs['Y'],repeat_rule.inputs[0])
rule_gap = pn.new('ShaderNodeMath')
rule_gap.operation='LESS_THAN'
rule_gap.inputs[1].default_value=.00145
pl.new(repeat_rule.outputs[0],rule_gap.inputs[0])
blue_ink=pn.new('ShaderNodeMixRGB')
blue_ink.inputs[2].default_value=(.258,.328,.381,1)
pl.new(rule_gap.outputs[0],blue_ink.inputs[0])
pl.new(fiber_color,blue_ink.inputs[1])
pl.new(blue_ink.outputs[0],pn.get('Principled BSDF').inputs['Base Color'])
under_page=material('Off-white unprinted paper edges',(.72,.67,.57),.87,0,.0014)


def sheet_surface(u,v,level):
    curl = .0035*u**6*(1-v)**8+.0016*u**4*v**7
    ripple = .00050*math.sin(7*u+8*v)+.00031*math.sin(15*u+3*v)
    px=.0011+.1378*u+.00065*math.sin(v*math.tau)*u**5
    py=-.0935+.187*v+.00065*math.sin(u*9)*(2*v-1)**5 + .00039*math.sin(level*1.93)
    pz=.0133+level*.000208+curl*max(.12,1+level*.022)+ripple
    pz+=.00058*(1-u)**8
    return book_transform @ Vector((px,py,pz))


def paper_leaf(name, level, mat):
    cols, rows = (62,108) if level>=-1 else (28,58)
    hole_positions=(-.0711,-.0546,-.0381,.0381,.0546,.0711)
    mesh=bpy.data.meshes.new(name)
    vertices=[sheet_surface(i/cols,j/rows,level) for j in range(rows+1) for i in range(cols+1)]
    faces=[]
    for j in range(rows):
        for i in range(cols):
            px=.0011+.1378*(i+.5)/cols
            py=-.0935+.187*(j+.5)/rows
            if any((px-.0045)**2+(py-hy)**2<.0024**2 for hy in hole_positions):
                continue
            q=j*(cols+1)+i
            faces.append((q,q+1,q+cols+2,q+cols+1))
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    collection.objects.link(obj)
    mesh.materials.append(mat)
    uv=mesh.uv_layers.new()
    for loop in mesh.loops:
        j,i=divmod(loop.vertex_index,cols+1)
        uv.data[loop.index].uv=(i/cols,j/rows)
    for face in mesh.polygons:
        face.use_smooth=True
    obj.modifiers.new('Real paper thickness','SOLIDIFY').thickness=.00105


for i in range(-42,0):
    paper_leaf(f'Paper stack leaf {i+43:02}',i,under_page)
paper_leaf('Ruled top page with lifted corner',0,rule_paper)
graphite = material('Worn graphite notes',(.105,.10,.088),.89)
note_rng=random.Random(66)
for row, chars in [(.79,7),(.72,9),(.655,6)]:
    u=.18
    for _ in range(chars):
        width=note_rng.uniform(.026,.046)
        points=[sheet_surface(u+width*f,row+note_rng.uniform(-.012,.017),0)+Vector((0,0,.0009))
                for f in (0,.32,.64,1)]
        tube('Small pencil shorthand',points,.00132,graphite)
        u+=width+note_rng.uniform(.004,.018)
for mark in [[(.15,.53),(.18,.515),(.224,.55)],[.18,.25,.34,.44,.51]]:
    if isinstance(mark[0],tuple):
        points=mark
    else:
        points=[(u,.505+note_rng.uniform(-.002,.003)) for u in mark]
    tube('Pencil check mark and underline',
         [sheet_surface(u,v,0)+Vector((0,0,.001)) for u,v in points],.0014,graphite)


# A household lamp with stitched, translucent cloth around an actual interior light.
lx, ly = x-3.25, y+1.68
stoneware = material('Oatmeal glaze on thrown stoneware',(.34,.255,.155),.40,0,.009)
stn = stoneware.node_tree.nodes
stl = stoneware.node_tree.links
glaze = stn.get('Principled BSDF')
glaze.inputs['Coat Weight'].default_value=.19
glaze.inputs['Coat Roughness'].default_value=.28
clay_coordinates = stn.new('ShaderNodeTexCoord')
clay_mottle=stn.new('ShaderNodeTexNoise')
clay_mottle.inputs['Scale'].default_value=7.5
clay_mottle.inputs['Detail'].default_value=3.2
stl.new(clay_coordinates.outputs['Object'],clay_mottle.inputs['Vector'])
clay_color=stn.new('ShaderNodeValToRGB')
clay_color.color_ramp.elements[0].position=.22
clay_color.color_ramp.elements[0].color=(.25,.191,.125,1)
clay_color.color_ramp.elements[1].position=.78
clay_color.color_ramp.elements[1].color=(.425,.353,.229,1)
stl.new(clay_mottle.outputs['Fac'],clay_color.inputs['Fac'])
stl.new(clay_color.outputs[0],glaze.inputs['Base Color'])
shade = material('Scanned ivory linen and lamp shade liner',(.55,.47,.35),.86)
cloth_color, cloth_normal = scan_surface(shade,'Fabric001',(7.5,1.55),(.94,.878,.77),.52)
shade_nt = shade.node_tree
shade_bsdf = shade_nt.nodes.get('Principled BSDF')
shade_bsdf.inputs['Sheen Weight'].default_value=.22
shade_bsdf.inputs['Emission Color'].default_value=(.89,.58,.31,1)
height_coords=shade_nt.nodes.new('ShaderNodeTexCoord')
height_axis=shade_nt.nodes.new('ShaderNodeSeparateXYZ')
shade_nt.links.new(height_coords.outputs['UV'],height_axis.inputs[0])
shade_glow=shade_nt.nodes.new('ShaderNodeValToRGB')
shade_glow.color_ramp.elements[0].color=(.12,.12,.12,1)
shade_glow.color_ramp.elements[1].color=(.055,.055,.055,1)
shade_glow.color_ramp.elements.new(.43).color=(.39,.39,.39,1)
shade_glow.color_ramp.interpolation='EASE'
shade_nt.links.new(height_axis.outputs['Y'],shade_glow.inputs['Fac'])
shade_nt.links.new(shade_glow.outputs[0],shade_bsdf.inputs['Emission Strength'])
transmissive_cloth=shade_nt.nodes.new('ShaderNodeBsdfTranslucent')
shade_nt.links.new(cloth_color,transmissive_cloth.inputs['Color'])
shade_nt.links.new(cloth_normal,transmissive_cloth.inputs['Normal'])
cloth_mix=shade_nt.nodes.new('ShaderNodeMixShader')
cloth_mix.inputs[0].default_value=.29
shade_nt.links.new(shade_bsdf.outputs[0],cloth_mix.inputs[1])
shade_nt.links.new(transmissive_cloth.outputs[0],cloth_mix.inputs[2])
shade_nt.links.new(cloth_mix.outputs[0],shade_nt.nodes.get('Material Output').inputs['Surface'])
binding = material('Folded linen shade binding',(.47,.382,.276),.87,0,.009)
binding_color, _ = scan_surface(binding,'Fabric001',(8.2,.095),(.84,.77,.66),.29)
fitting = material('Dark patinated lamp hardware',(.135,.103,.072),.47,.51,.004)
bulb = material('Frosted bulb glass',(.72,.59,.40),.42)
bulb_bsdf = bulb.node_tree.nodes.get('Principled BSDF')
bulb_bsdf.inputs['Emission Color'].default_value=(1,.66,.38,1)
bulb_bsdf.inputs['Emission Strength'].default_value=2.6


def turn_lamp_part(name, profile, mat, handmade=0):
    steps=128
    vertices=[]
    for radius, height in profile:
        for index in range(steps):
            angle=math.tau*index/steps
            rad=radius*(1+handmade*(.42*math.sin(3*angle+.5*height)+.23*math.cos(5*angle-height)))
            vertices.append((lx+rad*math.cos(angle),ly+rad*math.sin(angle),top+height))
    faces=[(j*steps+i,j*steps+(i+1)%steps,(j+1)*steps+(i+1)%steps,(j+1)*steps+i)
           for j in range(len(profile)-1) for i in range(steps)]
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    collection.objects.link(obj)
    mesh.materials.append(mat)
    uv=mesh.uv_layers.new()
    height_span=profile[-1][1]-profile[0][1]
    for face in mesh.polygons:
        face.use_smooth=True
        for index in face.loop_indices:
            j,i=divmod(mesh.loops[index].vertex_index,steps)
            azimuth=1.0 if face.index%steps==steps-1 and i==0 else i/steps
            uv.data[index].uv=(azimuth,(profile[j][1]-profile[0][1])/height_span)
    return obj


turn_lamp_part('Thrown ceramic lamp base',
    [(.015,.028),(.44,.028),(.50,.049),(.525,.11),(.536,.24),(.531,.39),(.51,.53),
     (.466,.67),(.404,.79),(.328,.89),(.25,.978),(.177,1.062),(.146,1.117),(.139,1.18),(.015,1.18)],stoneware,.022)
cylinder('Lamp felt foot',(lx,ly,top+.022),.455,.043,rubber,.012)
cylinder('Lamp threaded collar',(lx,ly,top+1.203),.123,.108,fitting,.010)
cylinder('Lamp socket stem',(lx,ly,top+1.421),.062,.37,fitting,.006)
cylinder('Insulated lamp socket',(lx,ly,top+1.655),.112,.128,rubber,.014)
bulb_shell=turn_lamp_part('Frosted bulb inside the shade',
    [(.03,1.70),(.088,1.73),(.123,1.82),(.155,1.93),(.146,2.04),(.102,2.12),(.009,2.15)],bulb)
bulb_shell.visible_shadow=False
lamp_shade=turn_lamp_part('Woven, slightly tapered lamp shade',
    [(.910,1.63),(.905,1.66),(.824,2.07),(.736,2.56),(.72,2.643),(.719,2.66)],shade,.009)
lamp_shade.modifiers.new('Linen and inner liner thickness','SOLIDIFY').thickness=.012
turn_lamp_part('Lower rolled shade hem',[(.908,1.640),(.916,1.652),(.917,1.672),(.908,1.681)],binding)
turn_lamp_part('Upper rolled shade hem',[(.719,2.640),(.726,2.648),(.726,2.663),(.715,2.674)],binding)
seam_angle=-.52
tube('Small fabric join on the lamp shade',[(lx+rad*math.cos(seam_angle),ly+rad*math.sin(seam_angle),top+z)
     for rad,z in [(.912,1.68),(.864,1.89),(.824,2.075),(.777,2.31),(.725,2.64)]],.0048,binding)
for angle in (.62,.62+math.tau/3,.62+2*math.tau/3):
    tube('Shade inner wire support',[(lx,ly,top+2.254),
          (lx+.37*math.cos(angle),ly+.37*math.sin(angle),top+2.309),
          (lx+.764*math.cos(angle),ly+.764*math.sin(angle),top+2.435)],.010,fitting)
cylinder('Shade support to socket',(lx,ly,top+2.218),.043,.39,fitting,.006)
tube('Cord from the ceramic base',[(lx,ly+.507,top+.115),(lx+.14,ly+.63,top+.026),
     (lx+.53,ly+.65,top+.020),(lx+.82,ly+.94,top+.020),(lx+.67,ly+1.03,top-.065),
     (lx+.67,ly+1.09,top-.57)],.019,cord)


def area(name, loc, target, energy, size, color):
    data = bpy.data.lights.new(name,'AREA')
    data.energy=energy
    data.shape='DISK'
    data.size=size
    data.color=color
    obj=bpy.data.objects.new(name,data)
    collection.objects.link(obj)
    obj.location=loc
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


inside=bpy.data.lights.new('Warm light inside the cloth shade','POINT')
inside.energy=42
inside.color=(1,.735,.51)
inside.shadow_soft_size=.145
bulb_light=bpy.data.objects.new('Warm light inside the cloth shade',inside)
collection.objects.link(bulb_light)
bulb_light.location=(lx,ly,top+1.975)
area('Soft downward spill from the lampshade',(lx,ly,top+1.62),(lx-.10,ly-.42,top),13,1.31,(1,.80,.62))
area('Soft evening window spill',(23.2,-3.7,9.4),(16,2,1),220,10.5,(.90,.94,1))
area('Warm ceiling bounce',(18.0,8.6,10.3),(19,9,0),116,8,(1,.81,.66))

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
bpy.ops.wm.save_as_mainfile(filepath=str(base_dir/'room-tablet-v2.blend'),compress=True)

