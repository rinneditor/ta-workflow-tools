"""Exercise the sidebar commands in a new Blender factory scene."""
import sys
import tempfile
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ta_workflow_tools as addon
from ta_workflow_tools.utils import get_fcurve_collections, bone_selected

addon.register()
ctx = bpy.context
scene = ctx.scene
props = scene.dancetool
ops = bpy.ops.dancetool
cube = ctx.active_object
cube.shape_key_add(name='Basis')
fixed = cube.shape_key_add(name='Fixed')
fixed.value = 0.5
assert ops.clear_shape_keys() == {'CANCELLED'}
animated = cube.shape_key_add(name='Smile')
animated.value = 1
animated.keyframe_insert('value', frame=1)
assert ops.clear_shape_keys() == {'FINISHED'}
assert fixed.value == 0.5 and animated.value == 0

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    image = bpy.data.images.new('Base', width=4, height=4)
    image.filepath_raw = str(root / 'T_Body_D.png')
    image.file_format = 'PNG'
    image.save()
    cube.active_material.name = 'MI_Body'
    props.tex_source_dir = temp
    props.tex_export_dir = str(root / 'textures')
    props.tex_update_paths = False
    assert ops.apply_materials() == {'FINISHED'}
    assert ops.collect_textures() == {'FINISHED'}
    assert (root / 'textures/T_Body_D.png').stat().st_size > 0
    props.render_out_dir = temp
    props.render_res_x = props.render_res_y = 64
    props.render_samples = 1
    props.render_engine = 'CYCLES'
    scene.frame_start, scene.frame_end = 1, 2
    scene.frame_set(1)
    assert ops.render(render_still=True) == {'FINISHED'}
    assert (root / 'dance_0001.png').stat().st_size > 0
    assert ops.render(render_still=False) == {'FINISHED'}
    assert any(p.stat().st_size > 0 for p in root.glob('*.mp4'))

bpy.ops.object.armature_add(enter_editmode=True)
arm = ctx.active_object
root = arm.data.edit_bones[0]
root.name = 'HairRoot'
tip = arm.data.edit_bones.new('HairTip')
tip.parent = root
tip.head, tip.tail = root.tail, (1, 0, 1)
bpy.ops.object.mode_set(mode='POSE')
bones = arm.pose.bones
props.bone_search = 'tip'
assert ops.bones_by_name() == {'FINISHED'} and bone_selected(bones[1])
assert ops.select_bones(action='INVERT') == {'FINISHED'} and bone_selected(bones[0])
assert ops.select_bones(action='DESELECT') == {'FINISHED'}
bones[0].location.x = 1
assert ops.clear_pose() == {'CANCELLED'} and bones[0].location.x == 1
assert ops.pick_bone(bone_name='HairRoot') == {'FINISHED'}
assert ops.clear_pose() == {'FINISHED'} and bones[0].location.x == 0
props.anim_speed = 2
for frame in (1.5, 21.5):
    bones[0].location.x = frame / 20
    bones[0].keyframe_insert('location', frame=frame)
    if frame == 1.5:
        assert ops.change_speed() == {'CANCELLED'}
assert ops.change_speed() == {'FINISHED'}
props.kf_offset = 2
assert ops.move_keyframes() == {'FINISHED'}
curve = get_fcurve_collections(arm.animation_data.action, arm)[0][0]
assert [k.co.x for k in curve.keyframe_points] == [3.5, 13.5]
assert ops.select_bones(action='SELECT') == {'FINISHED'}
scene.frame_set(5, subframe=0.25)
source = arm.animation_data.action
assert ops.add_physics() == {'FINISHED'}
assert arm.animation_data.action != source and scene.rigidbody_world is None
assert scene.frame_subframe == 0.25
assert not any(o.name.startswith('DFT_') for o in scene.objects)
assert any(fc.keyframe_points and 'HairTip' in fc.data_path and 'rotation' in fc.data_path
           and max(k.co.y for k in fc.keyframe_points) - min(k.co.y for k in fc.keyframe_points) > 0.001
           for col in get_fcurve_collections(arm.animation_data.action, arm) for fc in col)
assert ops.bake_anim() == {'FINISHED'}
assert ops.clear_bone_anim() == {'FINISHED'}
assert ops.clear_bone_anim() == {'CANCELLED'}
addon.unregister()
print('PASS sidebar controls, materials, PNG/MP4, motion, physics and cleanup')
