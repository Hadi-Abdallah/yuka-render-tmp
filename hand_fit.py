# Fits the trackpad hand rig to the owner's own hand, filmed with a phone, frame by frame.
#   blender -b --factory-startup -P hand_fit.py -- TRACK.json OUT.json [STEP] [MESH_FRAMES]
# TRACK.json: MediaPipe hand landmarks per video frame (see hand_track.py): 21 image points (x, y
# normalised, z relative depth) per frame. For each STEP-th frame this solves the hand's rigid
# placement in the phone camera and the finger angles (same angle convention as hand_pose.py) so the
# rig's joints project onto the landmarks. OUT.json gets, per frame: R, t (camera = OpenCV axes,
# units 1 = 10 cm), angles, rms error in px. For MESH_FRAMES (comma list) it also writes OUT-mesh-<f>.npz:
# the posed skin (subdivided) projected into the frame, for overlays and for the skin projection.
import bpy, sys, json, math
import numpy as np
from pathlib import Path
from mathutils import Matrix, Vector, Euler

base_dir = str(Path(__file__).resolve().parent)
exec(open(base_dir+'/hand_build.py').read())
exec(open(base_dir+'/hand_pose.py').read())

argv = sys.argv[sys.argv.index('--')+1:]
track = json.load(open(argv[0]))
out_path = argv[1]
step = int(argv[2]) if len(argv) > 2 else 3
mesh_frames = [int(x) for x in argv[3].split(',')] if len(argv) > 3 and argv[3] else []

IMG_W, IMG_H = 1080, 1920
FOC = float(__import__('os').environ.get('FOC', 1400))     # phone main camera, ~26 mm equivalent, stabilised crop
CX, CY = IMG_W/2, IMG_H/2

bpy.ops.wm.read_factory_settings(use_empty=True)
arm, ob, joints = build_hand()
bones = arm.data.bones
rest = {b.name: np.array(b.matrix_local) for b in bones}
rel = {b.name: np.linalg.inv(rest[b.parent.name]) @ rest[b.name] for b in bones if b.parent}

FING = ('index', 'middle', 'ring', 'pinky')
# MediaPipe landmark -> (bone, point in the bone's local frame)
def tail(b):
    return (0.0, bones[b].length, 0.0)
LM = [('hand', (0, 0, 0))]
LM += [('thumb.1', (0, 0, 0)), ('thumb.2', (0, 0, 0)), ('thumb.3', (0, 0, 0)), ('thumb.3', tail('thumb.3'))]
for f in FING:
    LM += [(f+'.1', (0, 0, 0)), (f+'.2', (0, 0, 0)), (f+'.3', (0, 0, 0)), (f+'.3', tail(f+'.3'))]
LM_loc = [np.array(p+(1.0,)) for _, p in LM]

# angle vector layout
NAMES = []
for f in FING:
    NAMES += [(f+'.1', 0), (f+'.1', 1), (f+'.2', 0), (f+'.3', 0)]
NAMES += [('thumb.1', 0), ('thumb.1', 1), ('thumb.1', 2), ('thumb.2', 0), ('thumb.3', 0)]
NA = len(NAMES)
LIM = []
for b, k in NAMES:
    if b.startswith('thumb'):
        LIM.append((-70, 45) if k == 0 else (-45, 45))
    elif k == 1:
        LIM.append((-22, 22))
    elif b.endswith('.1'):
        LIM.append((-90, 30))
    elif b.endswith('.2'):
        LIM.append((-110, 5))
    else:
        LIM.append((-85, 12))
LIM = np.array(LIM, float)
PRIOR = np.zeros(NA)
for i, (b, k) in enumerate(NAMES):
    if k == 0 and not b.startswith('thumb'):
        PRIOR[i] = -20.0

def angles_dict(a):
    d = {}
    for (b, k), v in zip(NAMES, a):
        cur = list(d.get(b, (0.0, 0.0, 0.0)))
        cur[k] = v
        d[b] = tuple(cur)
    return d

_rot_cache = {}
def brot(fl, sp, tw):
    return np.array(Euler((math.radians(fl), math.radians(tw), math.radians(sp)), 'ZXY').to_matrix().to_4x4())

def fk_all(a):
    """armature-space pose matrices of every finger bone for angle vector a (hand at rest)"""
    d = angles_dict(a)
    M = {'hand': rest['hand']}
    for f in FING+('thumb',):
        par = 'hand'
        for k in (1, 2, 3):
            b = f'{f}.{k}'
            fl, sp, tw = d.get(b, (0, 0, 0))
            M[b] = M[par] @ rel[b] @ brot(fl, sp, tw)
            par = b
    return M

def points(a):
    M = fk_all(a)
    return np.array([(M[b] @ p)[:3] for (b, _), p in zip(LM, LM_loc)])

def rodrigues(w):
    th = np.linalg.norm(w)
    if th < 1e-12:
        return np.eye(3)
    k = w/th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3)+math.sin(th)*K+(1-math.cos(th))*K@K

def project(Pc):
    return np.stack([FOC*Pc[:, 0]/Pc[:, 2]+CX, FOC*Pc[:, 1]/Pc[:, 2]+CY], 1)

W2D = np.ones(21); W2D[0] = 0.7              # the wrist landmark is the vaguest
ZW = 0.25

def residual(R0, x, uv, zrel, prev):
    R = rodrigues(x[:3]) @ R0
    t = x[3:6]; a = x[6:]
    Pc = points(a) @ R.T+t
    if np.any(Pc[:, 2] < 0.3):
        return np.full(21*3+NA*2, 1e3)
    r2 = ((project(Pc)-uv)*W2D[:, None]).ravel()
    dz = (Pc[:, 2]-Pc[0, 2])*FOC/Pc[0, 2]
    rz = (dz-zrel*IMG_W)*ZW
    rp = (a-PRIOR)*0.12
    rt = (a-prev)*0.25 if prev is not None else np.zeros(NA)
    return np.concatenate([r2, rz, rp, rt])

def kabsch(A, B):
    """R, c with B ~ R A + c"""
    ca, cb = A.mean(0), B.mean(0)
    H = (A-ca).T@(B-cb)
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T@U.T))
    R = Vt.T@np.diag([1, 1, d])@U.T
    return R, cb-R@ca

def init_rigid(a, uv, world):
    P = points(a)
    idx = [0, 5, 9, 13, 17, 1]
    R, _ = kabsch(P[idx]*0.1, np.array(world)[idx])
    # translation: linear least squares on the projection equations
    Q = P@R.T
    A = []; b = []
    for i in range(21):
        u, v = uv[i]-(CX, CY)
        A.append([FOC, 0, -u]); b.append(u*Q[i, 2]-FOC*Q[i, 0])
        A.append([0, FOC, -v]); b.append(v*Q[i, 2]-FOC*Q[i, 1])
    t = np.linalg.lstsq(np.array(A), np.array(b), rcond=None)[0]
    return R, t

def solve(fr, warm):
    lm = np.array(fr['img'])
    uv = lm[:, :2]*(IMG_W, IMG_H)
    zrel = lm[:, 2]-lm[0, 2]
    if warm is None:
        a = PRIOR.copy()
        R0, t = init_rigid(a, uv, fr['world'])
        prev = None
    else:
        R0, t, a = warm[0], warm[1].copy(), warm[2].copy()
        prev = warm[2]
    x = np.concatenate([np.zeros(3), t, a])
    lam = 1e-2
    r = residual(R0, x, uv, zrel, prev); cost = r@r
    steps = np.concatenate([np.full(3, 1e-3), np.full(3, 1e-3), np.full(NA, 0.3)])
    for it in range(40):
        J = np.zeros((len(r), len(x)))
        for k in range(len(x)):
            dx = x.copy(); dx[k] += steps[k]
            J[:, k] = (residual(R0, dx, uv, zrel, prev)-r)/steps[k]
        JJ = J.T@J; g = J.T@r
        while True:
            dxs = np.linalg.solve(JJ+lam*np.diag(np.diag(JJ)+1e-6), -g)
            xn = x+dxs
            xn[6:] = np.clip(xn[6:], LIM[:, 0], LIM[:, 1])
            rn = residual(R0, xn, uv, zrel, prev); cn = rn@rn
            if cn < cost:
                x, r, cost = xn, rn, cn; lam = max(lam/3, 1e-6); break
            lam *= 4
            if lam > 1e6:
                break
        # fold the rotation update into R0
        R0 = rodrigues(x[:3]) @ R0; x[:3] = 0
        if lam > 1e6 or np.linalg.norm(dxs) < 1e-5:
            break
    a = x[6:]; t = x[3:6]
    Pc = points(a) @ R0.T+t
    err = project(Pc)-uv
    rms = float(np.sqrt(np.mean(np.sum(err**2, 1))))
    solve.err = err
    return R0, t, a, rms

def run(frames, verbose=True):
    results = {}
    warm = None
    for i in frames:
        fr = track[i]
        if 'img' not in fr:
            warm = None; continue
        R, t, a, rms = solve(fr, warm)
        if rms > 25:                     # lost: start again from the landmarks
            R, t, a, rms = solve(fr, None)
        warm = (R, t, a) if rms < 25 else None
        results[i] = {'R': R.tolist(), 't': t.tolist(), 'angles': {f'{b}:{k}': float(v) for (b, k), v in zip(NAMES, a)},
                      'rms': rms, 'err': solve.err.round(1).tolist(), '_a': a}
        if verbose and i % 60 == 0:
            print('FIT', i, round(rms, 1), flush=True)
    return results

def calibrate(rounds=4):
    """MediaPipe puts its landmarks on the skin where it learned them (the wrist landmark well into the
    wrist, knuckle landmarks on top of the knuckles); move each landmark's anchor in its bone's frame to
    where the rays through the tracked points pass the fitted rig, averaged over many frames."""
    global LM_loc
    sample = list(range(0, len(track), 15))
    for r in range(rounds):
        res = run(sample, verbose=False)
        acc = [[] for _ in range(21)]
        for i, rs in res.items():
            if rs['rms'] > 30:
                continue
            R = np.array(rs['R']); t = np.array(rs['t']); M = fk_all(rs['_a'])
            uv = np.array(track[i]['img'])[:, :2]*(IMG_W, IMG_H)
            for k, (b, _) in enumerate(LM):
                Pc = R @ (M[b] @ LM_loc[k])[:3]+t
                d = np.array([(uv[k, 0]-CX)/FOC, (uv[k, 1]-CY)/FOC, 1.0]); d /= np.linalg.norm(d)
                q = d*(d@Pc)
                pa = R.T@(q-t)
                acc[k].append((np.linalg.inv(M[b]) @ np.r_[pa, 1.0])[:3])
        rms = np.median([rs['rms'] for rs in res.values()])
        new = []
        for k in range(21):
            m = np.median(np.array(acc[k]), 0) if acc[k] else LM_loc[k][:3]
            new.append(np.r_[LM_loc[k][:3]+0.8*(m-LM_loc[k][:3]), 1.0])
        LM_loc = new
        print('CALIB', r, 'median rms', round(float(rms), 1), flush=True)
    return [p[:3].tolist() for p in LM_loc]

anchors = calibrate() if __import__('os').environ.get('CALIB', '1') == '1' else None
results = run(sorted(set(range(0, len(track), step)) | set(mesh_frames)))
for rs in results.values():
    rs.pop('_a')
json.dump({'focal': FOC, 'size': [IMG_W, IMG_H], 'anchors': anchors,
           'landmark_bones': [b for b, _ in LM], 'frames': results}, open(out_path, 'w'))

# posed, subdivided skin projected into the chosen frames
for i in mesh_frames:
    rs = results.get(i)
    if rs is None:
        continue
    G = np.eye(4); G[:3, :3] = rs['R']; G[:3, 3] = rs['t']
    a = np.array([rs['angles'][f'{b}:{k}'] for b, k in NAMES])
    apply_pose(arm, Matrix(rest['hand'].tolist()), angles_dict(a))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    V = np.array([v.co[:] for v in me.vertices])
    me.calc_loop_triangles()
    T = np.array([t.vertices[:] for t in me.loop_triangles])
    uvl = me.uv_layers.active.data
    TUV = np.array([[uvl[l].uv[:] for l in t.loops] for t in me.loop_triangles])
    ev.to_mesh_clear()
    Vc = V @ np.array(rs['R']).T+np.array(rs['t'])
    np.savez(out_path.replace('.json', f'-mesh-{i}.npz'), uv=project(Vc), z=Vc[:, 2], cam=Vc, rest=V, tri=T, tuv=TUV)
print('DONE', len(results))
