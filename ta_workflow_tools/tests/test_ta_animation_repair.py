import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ta_workflow_tools as addon
from ta_workflow_tools.animation_repair import repair_animation_channels
from ta_workflow_tools.utils import get_fcurve_collections, bone_name_from_path


def curves(action, arm):
    return [fc for col in get_fcurve_collections(action, arm) for fc in col]


def snapshot(action, arm):
    return [(fc.data_path, fc.array_index, tuple(tuple(k.co) for k in fc.keyframe_points))
            for fc in curves(action, arm)]


def matrices(arm):
    return {p.name: p.matrix.copy() for p in arm.pose.bones}


def error(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(4) for j in range(4))


addon.register()
data = bpy.data.armatures.new('RepairTestRig')
arm = bpy.data.objects.new('RepairTestRig', data)
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for name, parent, head in (('Root', None, (0, 0, 0)),
                           ('Bip001Head', 'Root', (0, 0, 1)),
                           ('Bone_Hair001', 'Bip001Head', (0, 0, 2))):
    b = data.edit_bones.new(name)
    b.head = head
    b.tail = (head[0], head[1], head[2] + 0.4)
    if parent:
        b.parent = data.edit_bones[parent]
bpy.ops.object.mode_set(mode='POSE')


def make_action(name, ribbon):
    arm.animation_data_create()
    arm.animation_data.action = None
    for frame in (1, 3):
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
            pb.rotation_mode = 'QUATERNION'
            if ribbon:
                if pb.name == 'Root':
                    pb.rotation_quaternion = Quaternion((1, 0, 0), math.pi / 2)
                elif pb.name.startswith('Bone_Hair'):
                    pb.rotation_quaternion = Quaternion((0, 0, 1), frame * 0.15)
            elif pb.name == 'Bip001Head':
                pb.location.x = frame * 0.1
            for prop in ('location', 'rotation_quaternion', 'scale'):
                pb.keyframe_insert(data_path=prop, frame=frame)
        arm['preserved_property'] = float(frame)
        arm.keyframe_insert(data_path='["preserved_property"]', frame=frame)
    arm.animation_data.action.name = name
    return arm.animation_data.action


base = make_action('Stand3', False)
base_slot = arm.animation_data.action_slot
base_snapshot = snapshot(base, arm)
rib = make_action('Rib_Stand3', True)
rib_slot = arm.animation_data.action_slot
rib_snapshot = snapshot(rib, arm)
track = arm.animation_data.nla_tracks.new()
strip = track.strips.new('Stand3', 1, base)
strip.action_slot = base_slot
arm.animation_data.action = None
for pb in arm.pose.bones:
    pb.matrix_basis = Matrix.Identity(4)
bpy.context.scene.frame_set(2)
expected = matrices(arm)
arm.animation_data.action = rib
arm.animation_data.action_slot = rib_slot
bpy.context.scene.frame_set(2)
assert error(arm.pose.bones['Root'].matrix, expected['Root']) > 0.5

result = repair_animation_channels(bpy.context, arm, True)
assert result['removed'] == 20 and result['kept_bones'] == 1, result
assert arm.animation_data.action != rib and rib.use_fake_user
assert strip.action == base and not track.mute
assert all(error(arm.pose.bones[n].matrix, expected[n]) < 1e-5
           for n in ('Root', 'Bip001Head'))
assert abs(arm.pose.bones['Bone_Hair001'].rotation_quaternion.z) > 0.1
fixed = arm.animation_data.action
assert not repair_animation_channels(bpy.context, arm, True)['changed']
assert any(fc.data_path == '["preserved_property"]' for fc in curves(fixed, arm))

# Source data remains untouched, including actions referenced by NLA.
arm.animation_data.action = rib
arm.animation_data.action_slot = rib_slot
assert snapshot(rib, arm) == rib_snapshot
arm.animation_data.action = base
arm.animation_data.action_slot = base_slot
assert snapshot(base, arm) == base_snapshot

# Reverse layering: body action over the ribbon action.
strip.action = rib
strip.action_slot = rib_slot
arm.animation_data.action = None
for pb in arm.pose.bones:
    pb.matrix_basis = Matrix.Identity(4)
bpy.context.scene.frame_set(2)
hair_expected = arm.pose.bones['Bone_Hair001'].matrix_basis.copy()
arm.animation_data.action = base
arm.animation_data.action_slot = base_slot
bpy.context.scene.frame_set(2)
assert error(arm.pose.bones['Bone_Hair001'].matrix_basis, hair_expected) > 0.1
result = repair_animation_channels(bpy.context, arm, False)
assert result['removed'] == 10 and result['kept_bones'] == 2
assert error(arm.pose.bones['Bone_Hair001'].matrix_basis, hair_expected) < 1e-5
assert abs(arm.pose.bones['Bip001Head'].location.x - 0.2) < 1e-5

# Empty manual filters must cancel without creating an action or replacing it.
props = bpy.context.scene.dancetool
props.physics_auto_detect = False
props.physics_pattern = ''
before = arm.animation_data.action
count = len(bpy.data.actions)
try:
    repair_animation_channels(bpy.context, arm, True)
    raise AssertionError('Expected no-detection rejection')
except ValueError:
    pass
assert arm.animation_data.action == before and len(bpy.data.actions) == count
assert bpy.ops.dancetool.repair_physics_anim.get_rna_type().name == '修复物理动画'
assert bpy.ops.dancetool.repair_character_anim.get_rna_type().name == '修复角色动画'
addon.unregister()
print('PASS: NLA body/physics layering, removal of root override, source preservation, '
      'idempotence, slot preservation, unrelated channels, no-detection cancellation')
