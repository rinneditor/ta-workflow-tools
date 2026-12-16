"""Run in an independent Blender factory scene, never the live character scene."""
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ta_workflow_tools as addon
from ta_workflow_tools.utils import get_physics_bone_names, is_physics_bone_name

for name in ('Bone_Hair063_R', 'Bone_Piao0111_M', 'Bone_Skirt005_R',
             'Rig:Ribbon_01', 'HairRoot', 'cloth.001', '頭髪', '裙摆01'):
    assert is_physics_bone_name(name), name
for name in ('Root', 'Bip001Head', 'Bip001LThigh', 'WeaponProp01',
             'Bone_Chest001_L', 'Chair', 'Hairline', 'Tailor', 'Bone_Shoulder'):
    assert not is_physics_bone_name(name), name

addon.register()
props = bpy.context.scene.dancetool
assert props.physics_auto_detect is True
assert props.physics_pattern == '物理|physics'
data = bpy.data.armatures.new('TestRig')
arm = bpy.data.objects.new('TestRig', data)
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
names = ('Root', 'Bip001Head', 'Bone_Hair063_R', 'Bone_Piao0111_M',
         'Bone_Skirt005_R', 'Ribbon_01', 'CustomFlap')
for i, name in enumerate(names):
    bone = data.edit_bones.new(name)
    bone.head = (i, 0, 0)
    bone.tail = (i, 0, 1)
bpy.ops.object.mode_set(mode='OBJECT')
expected = set(names[2:6])
assert set(get_physics_bone_names(bpy.context, arm)) == expected
props.physics_pattern = 'CustomFlap'
assert set(get_physics_bone_names(bpy.context, arm)) == expected | {'CustomFlap'}
props.physics_auto_detect = False
assert get_physics_bone_names(bpy.context, arm) == ['CustomFlap']
props.physics_pattern = ''
assert not get_physics_bone_names(bpy.context, arm)
props.physics_auto_detect = True
assert set(get_physics_bone_names(bpy.context, arm)) == expected
assert bpy.ops.dancetool.select_physics_bones() == {'FINISHED'}
assert {p.name for p in arm.pose.bones if p.select} == expected

# Verify destructive consumers use the same range and leave body curves alone.
for name in names:
    pb = arm.pose.bones[name]
    pb.location = (0, 0, 0)
    pb.keyframe_insert(data_path='location', frame=1)
    pb.location.x = 0.1
    pb.keyframe_insert(data_path='location', frame=3)
assert bpy.ops.dancetool.clear_physics_keys() == {'FINISHED'}
from ta_workflow_tools.utils import get_fcurve_collections, bone_name_from_path
remaining = {bone_name_from_path(fc.data_path)
             for col in get_fcurve_collections(arm.animation_data.action, arm)
             for fc in col}
assert remaining == {'Root', 'Bip001Head', 'CustomFlap'}, remaining
assert bpy.ops.dancetool.fix_character_anim() == {'FINISHED'}
assert bpy.context.scene.dancetool.physics_auto_detect is True
addon.unregister()
print('PASS: registration, auto/manual matching, false positives, selection, '
      'physics key cleanup, character bake, unregister')
