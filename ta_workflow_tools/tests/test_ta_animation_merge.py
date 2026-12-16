"""Isolated Blender integration checks for NLA pose merging."""
import sys
from pathlib import Path
from unittest.mock import patch

import bpy
from mathutils import Matrix, Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ta_workflow_tools as addon
from ta_workflow_tools.animation_merge import merge_nla_actions, find_merge_strips
from ta_workflow_tools.utils import get_fcurve_collections

addon.register()
data = bpy.data.armatures.new('MergeRig')
arm = bpy.data.objects.new('MergeRig', data)
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for name, parent, z in (('Root', None, 0), ('Bip001Head', 'Root', 1),
                        ('Bone_Hair001', 'Bip001Head', 2)):
    bone = data.edit_bones.new(name)
    bone.head = (0, 0, z)
    bone.tail = (0, 0, z + 0.5)
    if parent:
        bone.parent = data.edit_bones[parent]
bpy.ops.object.mode_set(mode='OBJECT')
scene = bpy.context.scene
ad = arm.animation_data_create()


def make_action(name, bone_name, channel):
    ad.action = None
    for p in arm.pose.bones:
        p.matrix_basis = Matrix.Identity(4)
        p.rotation_mode = 'QUATERNION'
    pb = arm.pose.bones[bone_name]
    for frame in (0, 2, 4):
        if channel == 'location':
            pb.location.x = frame * 0.15
        else:
            pb.rotation_quaternion = Quaternion((0, 0, 1), frame * 0.1)
        pb.keyframe_insert(data_path=channel, frame=frame)
    action, slot = ad.action, ad.action_slot
    action.name = name
    return action, slot


base, base_slot = make_action('Stand3', 'Bip001Head', 'location')
rib, rib_slot = make_action('Rib_Stand3_Physics修复', 'Bone_Hair001', 'rotation_quaternion')
base_track = ad.nla_tracks.new()
base_strip = base_track.strips.new('Stand3', 10, base)
base_strip.action_slot = base_slot
base_strip.blend_type = 'COMBINE'
base_strip.repeat = 2.0
base_strip.scale = 1.5
rib_track = ad.nla_tracks.new()
rib_strip = rib_track.strips.new('Ribbon', 12, rib)
rib_strip.action_slot = rib_slot
rib_strip.blend_type = 'COMBINE'
rib_strip.influence = 0.6
ad.action = None
for p in arm.pose.bones:
    p.matrix_basis = Matrix.Identity(4)

# Existing constraints are preserved and should not be baked into local channels twice.
con = arm.pose.bones['Bip001Head'].constraints.new('LIMIT_LOCATION')
con.use_min_x = True
con.min_x = 0.2
con.owner_space = 'LOCAL'
# Selection is mandatory even if only two clips exist, with no state changes on rejection.
for base_selected, rib_selected in ((False, False), (True, False)):
    base_strip.select = base_selected
    rib_strip.select = rib_selected
    previous_count = len(bpy.data.actions)
    previous_action = ad.action
    try:
        merge_nla_actions(bpy.context, arm)
        raise AssertionError('Explicit pair selection is required')
    except ValueError as e:
        assert '当前选中' in str(e)
    assert len(bpy.data.actions) == previous_count and ad.action == previous_action
    assert not base_strip.mute and not rib_strip.mute
base_strip.select = True
rib_strip.select = True
assert len(find_merge_strips(arm)) == 2
frames = range(10, 23)
expected = {}
for frame in frames:
    scene.frame_set(frame)
    expected[frame] = {p.name: p.matrix.copy() for p in arm.pose.bones}
scene.frame_set(17, subframe=0.25)
old_mode = arm.mode
old_selection = [p.select for p in arm.pose.bones]
merged, start, end = merge_nla_actions(bpy.context, arm)
assert (start, end) == (10, 22), (start, end)
assert merged == ad.action and merged != base and merged != rib
assert base_strip.mute and rib_strip.mute
assert base_strip.action == base and rib_strip.action == rib
assert con in arm.pose.bones['Bip001Head'].constraints[:]
assert arm.mode == old_mode and [p.select for p in arm.pose.bones] == old_selection
assert scene.frame_current == 17 and scene.frame_subframe == 0.25
assert merged.frame_range[:] == (10.0, 22.0)
error = 0.0
for frame in frames:
    scene.frame_set(frame)
    for p in arm.pose.bones:
        error = max(error, max(abs(p.matrix[i][j] - expected[frame][p.name][i][j])
                               for i in range(4) for j in range(4)))
assert error < 1e-4, error
assert all(len(fc.keyframe_points) == 13
           for col in get_fcurve_collections(merged, arm) for fc in col)

# Failure midway must restore strip state, active action, current frame and slot.
base_strip.mute = False
rib_strip.mute = False
scene.frame_set(15, subframe=0.5)
before_action, before_slot = ad.action, ad.action_slot
before_actions = len(bpy.data.actions)
before_pose = {p.name: p.matrix_basis.copy() for p in arm.pose.bones}
with patch('ta_workflow_tools.animation_merge.anim_utils.bake_action',
           side_effect=RuntimeError('Injected failure')):
    try:
        merge_nla_actions(bpy.context, arm)
        raise AssertionError('Expected failure')
    except RuntimeError as e:
        assert str(e) == 'Injected failure'
assert ad.action == before_action and ad.action_slot == before_slot
assert not base_strip.mute and not rib_strip.mute
assert len(bpy.data.actions) == before_actions
assert scene.frame_current == 15 and scene.frame_subframe == 0.5
for p in arm.pose.bones:
    assert max(abs(p.matrix_basis[i][j] - before_pose[p.name][i][j])
               for i in range(4) for j in range(4)) < 1e-5

# More than two clips requires explicit pair selection; unrelated clip is excluded.
extra_track = ad.nla_tracks.new()
extra_strip = extra_track.strips.new('Unrelated', 10, base)
extra_strip.action_slot = base_slot
extra_strip.select = False
base_strip.select = False
rib_strip.select = False
try:
    find_merge_strips(arm)
    raise AssertionError('Ambiguous selection must fail')
except ValueError:
    pass
base_strip.select = True
rib_strip.select = True
assert [s for _, s in find_merge_strips(arm)] == [base_strip, rib_strip]
extra_strip.select = True
extra_strip.mute = True
try:
    find_merge_strips(arm)
    raise AssertionError('Three selected clips, even muted, must fail')
except ValueError as e:
    assert '当前选中 3 个' in str(e)
extra_strip.select = False
extra_strip.mute = False
extra_track.mute = True
base_track.is_solo = True
rib_track.is_solo = True
base_strip.mute = True
rib_strip.mute = True
ad.action = None
action, _, _ = merge_nla_actions(bpy.context, arm)
assert action == ad.action
assert extra_track.mute and not extra_strip.mute
assert not base_track.is_solo and not rib_track.is_solo
assert bpy.ops.dancetool.merge_anims.get_rna_type().name == '合并角色与物理动画'
addon.unregister()
print('PASS: complete pose merge, timing offsets/repeat/scale/influence, constraints, '
      'source preservation, frame/mode/selection preservation, failure rollback, '
      f'pair selection, unrelated track exclusion, solo handling; max matrix error={error:.8f}')
