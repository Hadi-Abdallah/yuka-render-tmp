# Desk layout and the first part of the take (frames -1..648), as the owner asked on Dec 12:
# - the phone on its stand stands to the right of the laptop, not in front of it, turned toward the chair;
# - the camera's moves in go to the laptop screen (they went to the phone), and the phone stays at the
#   right edge of the frame with about half of its screen in;
# - the shelves' own light strips are off (the books are lit by the room).
# exec()'d by rebuild_tablet_scene.py (globals: bpy, base_dir) after the second-desk camera keys and
# before filmed_look.py. The camera path is room2.py's (same key times, same handheld noise), re-keyed.
import bpy, math
from mathutils import Vector, Euler, noise

SCENE = bpy.context.scene
FPS = 24
DX, DY, YAW = 1.30, 0.0, -0.33       # phone + stand: 13 cm right (beside the laptop's corner), turned ~19 deg toward the chair
SHIFT = {0.0: 0.3, 27.0: 0.3}        # camera keys move right with the subject (default SHIFT_ALL)
SHIFT_ALL = 0.9
EDGE = 0.97                          # phone screen centre this far to the right edge (1 = on it): about half in
TL, LX = 27.0, 3.0

def _centre(o):
    cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return sum(cs, Vector())/8

def move_phone():
    y = bpy.data.objects['yaw']
    y.location.x += DX; y.location.y += DY; y.rotation_euler.z = YAW
    bpy.context.view_layer.update()

def shelf_lights_off():
    n = 0
    for o in bpy.data.objects:
        base = o.name.split('.')[0]
        if (o.type == 'LIGHT' and base == 'sl') or (o.type == 'MESH' and base == 'ls'):
            o.hide_render = True; o.hide_viewport = True; n += 1
    print('desk_layout: shelf lights off', n)

# ---- room2.py's camera path, with the moves in re-aimed
def _nz1(t, s_): return noise.noise(Vector((t, s_*17.3, s_*5.1)))
def _shake0(t, s_, a): return a*(_nz1(t*.55, s_)*1.0+_nz1(t*1.5, s_+9)*.42+_nz1(t*4.3, s_+21)*.10)
def _shake(t, s_, a):
    t = t % TL; w = max(0., (t-(TL-LX))/LX); w = w*w*(3-2*w)
    return _shake0(t, s_, a) if w == 0 else ((1-w)*_shake0(t, s_, a)+w*_shake0(t-TL, s_, a))/math.sqrt((1-w)**2+w*w)

K0 = [(0.0, (-1.95, -9.9, 4.0), (-.40, .0, .84), .30, .95), (4.0, (-.85, -8.8, 3.35), (-.02, -.1, .84), .26, 1.05),
      (7.6, (.45, -7.2, 2.65), (.36, -.8, .74), .06, 1.15), (12.0, (.92, -6.1, 2.10), (.56, -1.2, .66), .0, 1.25),
      (16.0, (.15, -7.5, 2.75), (.12, -.4, .82), .42, 1.3), (20.5, (-.62, -7.7, 2.80), (.16, -.6, .80), .28, 1.25),
      (22.8, (.66, -5.8, 2.05), (.60, -1.4, .62), .0, 1.2), (27.0, (-1.95, -9.9, 4.0), (-.40, .0, .84), .30, .95)]
MOVE_IN = (7.6, 12.0, 22.8)          # these went to the phone; now to the laptop screen

def _ndc_x(p, g, q, lens, sensor_h=36.0):
    d = (g-p).normalized()
    R = d.to_track_quat('-Z', 'Y').to_matrix()
    l = R.transposed() @ (q-p)
    tan_h = (sensor_h/2/lens)*(SCENE.render.resolution_x/SCENE.render.resolution_y)
    return (l.x/-l.z)/tan_h

def _solve(f, a, b, want):
    fa = f(a)-want
    for _ in range(60):
        m = (a+b)/2; fm = f(m)-want
        if (fm > 0) == (fa > 0): a, fa = m, fm
        else: b = m
    return (a+b)/2

def plan_keys(PC, LC, lens):
    K = []
    for t, p, g, foc, fs in K0:
        p = Vector(p)+Vector((SHIFT.get(t, SHIFT_ALL), 0, 0)); g = Vector(g)
        if t in MOVE_IN:
            # look at the screen (a touch below its centre, so the keys show); slide the camera sideways
            # until the phone sits on the right edge
            g = Vector((LC.x+0.15, LC.y-0.15, LC.z-0.12))
            x = _solve(lambda x: _ndc_x(Vector((x, p.y, p.z)), g, PC, lens), p.x-3, p.x+3, EDGE)
            p = Vector((x, p.y, p.z)); foc = 1.0
        else:
            gx = _solve(lambda x: -_ndc_x(p, Vector((x, g.y, g.z)), PC, lens), g.x-4, g.x+4, -EDGE)
            g = Vector((gx, g.y, g.z)); foc = 0.85
        K.append((t, tuple(p), tuple(g), foc, fs))
    return K

def rekey(K, PC, LC):
    def herm(t, f):
        ts = [k[0] for k in K]; i = max(0, min(len(K)-2, sum(1 for x_ in ts if x_ <= t)-1)); h_ = ts[i+1]-ts[i]
        u = max(0, min(1, (t-ts[i])/h_))
        def tg(j):
            if j in (0, len(K)-1): return 0
            d0 = (f(K[j])-f(K[j-1]))/(ts[j]-ts[j-1]); d1 = (f(K[j+1])-f(K[j]))/(ts[j+1]-ts[j])
            return 0 if d0*d1 <= 0 else 2*d0*d1/(d0+d1)
        return (2*u**3-3*u*u+1)*f(K[i])+(u**3-2*u*u+u)*h_*tg(i)+(-2*u**3+3*u*u)*f(K[i+1])+(u**3-u*u)*h_*tg(i+1)
    co = SCENE.camera; cd = co.data; per = bpy.data.objects.get('per')
    SCENE.frame_set(648); prev = co.rotation_euler.copy()        # stay euler-compatible with the keys after 648
    rows = []
    for i in range(648, -2, -1):
        t = (i/FPS) % TL
        p = Vector([herm(t, lambda k, a=a: k[1][a]) for a in range(3)]); g = Vector([herm(t, lambda k, a=a: k[2][a]) for a in range(3)])
        p += Vector((_shake(t, 1, .10), _shake(t, 2, .07), _shake(t, 3, .085)+.018*math.sin(t*2*math.pi*7/TL)))
        q = (g-p).to_track_quat('-Z', 'Y').to_euler('XYZ', prev)
        rot = Euler((q.x+_shake(t, 4, .0065), q.y+_shake(t, 5, .0075), q.z+_shake(t, 6, .0065)), 'XYZ')
        prev = rot
        f = PC.lerp(LC, max(0, min(1, herm(t, lambda k: k[3])+_shake(t, 7, .035))))
        rows.append((i, p, rot, (f-p).dot((g-p).normalized()), herm(t, lambda k: k[4])))
    for i, p, rot, fd, fs in rows:
        co.location = p; co.rotation_euler = rot; cd.dof.focus_distance = fd; cd.dof.aperture_fstop = fs
        co.keyframe_insert('location', frame=i); co.keyframe_insert('rotation_euler', frame=i)
        cd.dof.keyframe_insert('focus_distance', frame=i); cd.dof.keyframe_insert('aperture_fstop', frame=i)
        if per:
            per.location = p+Vector((.3+_shake(i/FPS, 11, .22), -2.6, -.55+_shake(i/FPS, 12, .10)))
            per.keyframe_insert('location', frame=i)

def apply():
    if SCENE.get('desk_layout'):
        return
    SCENE['desk_layout'] = 1
    move_phone(); shelf_lights_off()
    PC = _centre(bpy.data.objects['pscreen']); LC = _centre(bpy.data.objects['screen'])
    K = plan_keys(PC, LC, 40.0)
    for k in K:
        print('desk_layout: key', k[0], [round(v, 2) for v in k[1]], [round(v, 2) for v in k[2]], k[3])
    rekey(K, PC, LC)

if __name__ == '__main__' and 'base_dir' not in globals():
    apply()
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
elif 'base_dir' in globals():
    apply()
