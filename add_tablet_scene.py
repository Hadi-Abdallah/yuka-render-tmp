import bpy, math
from mathutils import Vector
s=bpy.context.scene
# The original scene uses roughly ten Blender units per metre.
def mat(n,c,metal=0,rough=.4):
 m=bpy.data.materials.new(n); m.diffuse_color=(*c,1); m.use_nodes=True; p=m.node_tree.nodes.get('Principled BSDF'); p.inputs['Base Color'].default_value=(*c,1); p.inputs['Metallic'].default_value=metal; p.inputs['Roughness'].default_value=rough; return m
def box(n,loc,dim,m,bev=.03):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc); o=bpy.context.object;o.name=n;o.dimensions=dim;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 if bev:
  b=o.modifiers.new('Soft machined edges','BEVEL');b.width=bev;b.segments=3;o.modifiers.new('Weighted corner normals','WEIGHTED_NORMAL')
 o.data.materials.append(m);return o
def curve(n,points,r,m):
 cu=bpy.data.curves.new(n,'CURVE');cu.dimensions='3D';cu.resolution_u=20;cu.bevel_depth=r;cu.bevel_resolution=5
 sp=cu.splines.new('BEZIER');sp.bezier_points.add(len(points)-1)
 for p,co in zip(sp.bezier_points,points): p.co=co;p.handle_left_type='AUTO';p.handle_right_type='AUTO'
 ob=bpy.data.objects.new(n,cu);s.collection.objects.link(ob);ob.data.materials.append(m);return ob
walnut=bpy.data.materials.get('desk') or mat('Secondary walnut',(0.15,.065,.035),rough=.32)
metal=mat('Brushed graphite aluminium',(.105,.11,.12),.85,.28); black=mat('Screen bezel',(.008,.009,.012),.15,.2); steel=mat('Stand satin aluminium',(.38,.39,.40),.8,.27); rubber=mat('Cable dark rubber',(.018,.02,.025),.05,.6)
# Separate desk, low-profile frame, and grounded cabinetry.
x=15.2; y=-.5; top=-.18; floor=-7.55
box('Tablet desk walnut top',(x,y,top-.18),(8.2,5.4,.36),walnut,.1)
for dx in (-3.65,3.65):
 for dy in (-2.15,2.15): box('Tablet desk leg',(x+dx,y+dy,(floor+top-.36)/2),(.20,.2,top-.36-floor),metal,.05)
box('Tablet desk modesty rail',(x,y+2,top-.75),(7.5,.16,.6),metal,.04)
# Landscape 13-inch iPad Pro: 281.6 x 215.5 x 5.1 mm, scaled 10:1.
# Tilt as a single assembly around X, with display facing camera (towards -Y).
root=bpy.data.objects.new('iPad Pro M5 assembly',None);s.collection.objects.link(root);root.location=(x,y-.35,top+1.65);root.rotation_euler[0]=math.radians(-12)
def component(n,local,dim,m,bev=.03):
 o=box(n,(0,0,0),dim,m,bev);o.parent=root;o.location=local;return o
component('iPad aluminium body',(0,0,0),(2.816,.051,2.155),metal,.12)
component('iPad glass bezel',(0,-.032,0),(2.79,.017,2.13),black,.10)
# A temporarily shared laptop screen material allows the render driver to update both displays.
screen=bpy.data.materials.get('lscreen'); component('iPad video display',(0,-.043,0),(2.62,.006,1.97),screen,.025)
component('iPad front camera',(0,-.049,1.025),(.045,.008,.045),black,.018)
# A solid angled stand and contact pads.
box('Stand base',(x,y-.20,top+.055),(2.0,1.6,.11),steel,.13)
support=box('Stand upright',(x,y+.25,top+.85),(.34,.18,1.65),steel,.07);support.rotation_euler[0]=math.radians(-12)
box('Stand tablet ledge',(x,y-.43,top+.48),(1.75,.40,.14),steel,.05)
curve('USB-C charging cable',[(x+1.4,y-.34,top+1.6),(x+1.75,y-.30,top+1.35),(x+2.05,y-.36,top+.15),(x+2.65,y+.15,top+.03),(x+3.8,y+2.3,top+.03),(x+3.9,y+2.4,top-1.2)],.035,rubber)
# Built-in storage anchors the second desk in a furnished room.
box('Wardrobe walnut carcass',(15.2,10.6,-1.4),(9.2,2.3,12.2),walnut,.10)
for dx in (-3.05,0,3.05):
 box('Wardrobe front panel',(15.2+dx,9.39,-1.4),(2.92,.10,11.8),walnut,.06)
 box('Wardrobe slim handle',(15.2+dx+.98,9.30,-1.35),(.055,.10,1.5),metal,.025)
# A soft source illuminates the desk and tablet like practical window fill.
light=bpy.data.lights.new('Tablet desk softbox','AREA'); light.energy=240; light.shape='DISK';light.size=5.0
lo=bpy.data.objects.new('Tablet desk softbox',light);s.collection.objects.link(lo);lo.location=(12,-4,7);lo.rotation_euler=(Vector((15.2,-.5,0))-lo.location).to_track_quat('-Z','Y').to_euler()
# End the established path at its original resting shot and continue towards the second desk.
c=s.camera
for frame,position,target,focus in [(672,(-2,-10,4),(-.4,0,.9),8.9),(740,(3,-11,4.2),(6,0,1),11),(815,(10,-9,3.5),(14.7,-.8,1.25),9),(900,(12.1,-7.3,2.9),(15.2,-.65,1.3),7.7),(960,(12.8,-6.5,2.65),(15.2,-.7,1.35),6.7)]:
 c.location=position; c.rotation_euler=(Vector(target)-c.location).to_track_quat('-Z','Y').to_euler();c.keyframe_insert('location',frame=frame);c.keyframe_insert('rotation_euler',frame=frame);c.data.dof.focus_distance=focus;c.data.dof.keyframe_insert('focus_distance',frame=frame)
s.frame_end=960
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath('//room-tablet-draft.blend'),compress=True)

