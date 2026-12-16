"""Isolated integration checks for copied actions and constraint-safe baking."""
import sys
from pathlib import Path
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ta_workflow_tools as addon
from ta_workflow_tools.animation_bake import bake_pose_action
from ta_workflow_tools.utils import get_fcurve_collections, bone_name_from_path, bone_selected


def snapshot(action, arm, excluded=None):
    return [(fc.data_path, fc.array_index,
             tuple((tuple(k.co), tuple(k.handle_left), tuple(k.handle_right), k.interpolation)
                   for k in fc.keyframe_points), tuple(m.type for m in fc.modifiers))
            for col in get_fcurve_collections(action, arm) for fc in col
            if bone_name_from_path(fc.data_path) != excluded]


def pose(arm):
    return {p.name: p.matrix.copy() for p in arm.pose.bones}


def check_pose(arm, expected):
    maximum = 0.0
    for frame, matrices in expected.items():
        bpy.context.scene.frame_set(frame)
        for pb in arm.pose.bones:
            maximum = max(maximum, max(abs(pb.matrix[i][j] - matrices[pb.name][i][j])
                                       for i in range(4) for j in range(4)))
    assert maximum < 1e-4, maximum
    return maximum


addon.register()
data = bpy.data.armatures.new('BakeRig')
arm = bpy.data.objects.new('BakeRig', data)
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for i, name in enumerate(('Root', 'Bone_Hair001')):
    bone = data.edit_bones.new(name)
    bone.head = (0, 0, i)
    bone.tail = (0, 0, i + 1)
    if i:
        bone.parent = data.edit_bones['Root']
bpy.ops.object.mode_set(mode='POSE')
for frame in (1, 2.5, 5):
    for i, pb in enumerate(arm.pose.bones):
        pb.location.x = frame * (i + 1) * 0.1
        pb.keyframe_insert('location', frame=frame)
source = arm.animation_data.action
source.name = 'Original'
other = bpy.data.objects.new('OtherSlotOwner', data)
bpy.context.collection.objects.link(other)
other.animation_data_create().action = source
other.animation_data.action_slot = source.slots.new('OBJECT', 'OtherSlot')
other.location.x = 2
other.keyframe_insert('location', frame=1)
other.location.x = 3
other.keyframe_insert('location', frame=5)
other_snapshot = snapshot(source, other)
for col in get_fcurve_collections(source, arm):
    for fc in col:
        if fc.data_path == 'pose.bones["Root"].location' and fc.array_index == 0:
            modifier = fc.modifiers.new('NOISE')
            modifier.strength = 0.05
constraint = arm.pose.bones['Root'].constraints.new('TRANSFORM')
target = bpy.data.objects.new('ConstraintTarget', None)
bpy.context.collection.objects.link(target)
target.location.x = 0.6
constraint.target = target
constraint.map_from = constraint.map_to = 'LOCATION'
constraint.from_min_x, constraint.from_max_x = 0, 1
constraint.to_min_x, constraint.to_max_x = 0, 1
constraint.mix_mode = 'ADD'
original_snapshot = snapshot(source, arm)
expected = {}
for frame in range(1, 6):
    bpy.context.scene.frame_set(frame)
    expected[frame] = pose(arm)
bpy.context.scene.frame_set(3, subframe=0.25)
selection = [bone_selected(p) for p in arm.pose.bones]
old_mode = arm.mode
result, start, end = bake_pose_action(bpy.context, arm)
assert result != source and source.use_fake_user and (start, end) == (1, 5)
assert constraint in arm.pose.bones['Root'].constraints[:] and not constraint.mute
assert bpy.context.scene.frame_current == 3 and bpy.context.scene.frame_subframe == 0.25
assert arm.mode == old_mode and [bone_selected(p) for p in arm.pose.bones] == selection
assert len(result.slots) == 2
other.animation_data.action = result
other.animation_data.action_slot = result.slots[1]
assert snapshot(result, other) == other_snapshot
other.animation_data.action = source
other.animation_data.action_slot = source.slots[1]
maximum = check_pose(arm, expected)
assert all(not fc.modifiers for col in get_fcurve_collections(result, arm) for fc in col)
assert all(len(fc.keyframe_points) == 5 for col in get_fcurve_collections(result, arm) for fc in col)
arm.animation_data.action = source
assert snapshot(source, arm) == original_snapshot

# A partial bake must preserve the untouched bone's exact channels.
untouched = snapshot(source, arm, excluded='Root')
partial, _, _ = bake_pose_action(bpy.context, arm, ['Root'])
assert snapshot(partial, arm, excluded='Root') == untouched
check_pose(arm, expected)

# Inject failure AFTER Blender changes the action and writes all keys.
before, before_slot = arm.animation_data.action, arm.animation_data.action_slot
before_fake = before.use_fake_user
before_count = len(bpy.data.actions)
bpy.context.scene.frame_set(4, subframe=0.5)
before_pose = pose(arm)
real_bake = addon.ops_anim.bake_pose_action.__globals__['anim_utils'].bake_action


def fail_after_bake(*args, **kwargs):
    real_bake(*args, **kwargs)
    raise RuntimeError('Injected after writing keys')


with patch('ta_workflow_tools.animation_bake.anim_utils.bake_action', side_effect=fail_after_bake):
    try:
        bake_pose_action(bpy.context, arm, ['Root'])
        raise AssertionError('Expected failure')
    except RuntimeError:
        pass
assert arm.animation_data.action == before and arm.animation_data.action_slot == before_slot
assert before.use_fake_user == before_fake and len(bpy.data.actions) == before_count
assert bpy.context.scene.frame_current == 4 and bpy.context.scene.frame_subframe == 0.5
assert [bone_selected(p) for p in arm.pose.bones] == selection and arm.mode == old_mode
assert all(max(abs(p.matrix[i][j] - before_pose[p.name][i][j])
               for i in range(4) for j in range(4)) < 1e-4 for p in arm.pose.bones)

# Both UI rebake operators create copies and preserve the source.
for operator in (bpy.ops.dancetool.fix_physics_anim, bpy.ops.dancetool.fix_character_anim):
    before = arm.animation_data.action
    curves = snapshot(before, arm)
    assert operator() == {'FINISHED'}
    assert arm.animation_data.action != before and before.use_fake_user
    baked = arm.animation_data.action
    arm.animation_data.action = before
    assert snapshot(before, arm) == curves
    arm.animation_data.action = baked
addon.unregister()

# No-source rigs must also recover their original lack of animation data on failure.
empty = bpy.data.objects.new('NoSource', data)
bpy.context.collection.objects.link(empty)
bpy.context.view_layer.update()
bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 3
with patch('ta_workflow_tools.animation_bake.anim_utils.bake_action', side_effect=fail_after_bake):
    try:
        bake_pose_action(bpy.context, empty)
        raise AssertionError('Expected failure')
    except RuntimeError:
        pass
assert empty.animation_data is None
no_source_action, _, _ = bake_pose_action(bpy.context, empty)
assert no_source_action == empty.animation_data.action
print(f'PASS: original action, partial channels, constraints, modifier/subframe resampling, '
      f'multiple slots, no-source rig, frame/selection/mode, post-write rollback '
      f'and both operators; max error={maximum:.8f}')
