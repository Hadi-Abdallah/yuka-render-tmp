# Pose helpers for the trackpad hand rig (exec()'d after hand_build.py).
# Finger angles are (flex, spread) in degrees: flex < 0 curls toward the palm, spread > 0 toward
# the thumb side, optional twist (rotation about the bone's local X then Z; Z of every finger bone = back of hand).
import math
from mathutils import Matrix, Vector, Euler

FINGER_BONES = [f'{f}.{k}' for f in ('thumb', 'index', 'middle', 'ring', 'pinky') for k in (1, 2, 3)]

def basis_rot(flex, spread=0.0, twist=0.0):
    return (Euler((math.radians(flex), math.radians(twist), math.radians(spread)), 'ZXY')).to_matrix().to_4x4()

def fk(arm, hand_M, angles, bone):
    """armature-space pose matrix of `bone` for hand pose hand_M and finger angles (no depsgraph)"""
    bones = arm.data.bones
    chain = []
    b = bones[bone]
    while b.name != 'hand':
        chain.append(b); b = b.parent
    M = hand_M
    parent = bones['hand']
    for b in reversed(chain):
        a = tuple(angles.get(b.name, (0,)))+(0, 0)
        M = M @ parent.matrix_local.inverted() @ b.matrix_local @ basis_rot(*a[:3])
        parent = b
    return M

def apply_pose(arm, hand_M, angles, forearm_M=None, upper_M=None):
    pb = arm.pose.bones
    roots = [('hand', hand_M), ('forearm', forearm_M), ('upperarm', upper_M)]
    for name, M in roots:
        if M is None:
            continue
        pb[name].rotation_mode = 'QUATERNION'
        basis = arm.data.bones[name].matrix_local.inverted() @ M
        loc, rot, sc = basis.decompose()
        pb[name].location = loc; pb[name].rotation_quaternion = rot; pb[name].scale = (1, 1, 1)
    for n in FINGER_BONES:
        a = tuple(angles.get(n, (0,)))+(0, 0)
        pb[n].rotation_mode = 'ZXY'
        pb[n].rotation_euler = (math.radians(a[0]), math.radians(a[2]), math.radians(a[1]))

def key_pose(arm, frame):
    for pb in arm.pose.bones:
        if pb.name in ('hand', 'forearm', 'upperarm'):
            pb.keyframe_insert('location', frame=frame); pb.keyframe_insert('rotation_quaternion', frame=frame)
        else:
            pb.keyframe_insert('rotation_euler', frame=frame)
