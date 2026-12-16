import sys
from pathlib import Path
import bpy
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ta_workflow_tools as addon
from ta_workflow_tools.actions import curves

addon.register()
bpy.ops.object.armature_add(enter_editmode=True)
arm = bpy.context.active_object
arm.data.edit_bones[0].name = 'Root'
hair = arm.data.edit_bones.new('HairTip')
hair.tail = (0, 0, 1)
bpy.ops.object.mode_set(mode='POSE')
ad = arm.animation_data_create()
props = bpy.context.scene.dancetool
for name, values in [('Walk', (1, 99)), ('Rib_Walk', (77, 2)), ('Stand', (3, 4))]:
    ad.action = None
    for frame in range(1, 7):
        for pb, value in zip(arm.pose.bones, values):
            pb.location.x = value*frame
            pb.keyframe_insert('location', frame=frame)
    ad.action.name = name
    for fc in curves(ad.action):
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR'


def run(mode, target=''):
    assert bpy.ops.dancetool.actions(mode=mode, target=target) == {'FINISHED'}, mode


def value(a, index, t):
    return curves(a)[index].evaluate(t)


run('MATCH')
run('BATCH')
merged = bpy.data.actions['Walk_Merged']
assert value(merged, 0, 4) == 4 and value(merged, 3, 4) == 8
assert ad.action.name == 'Stand'
props.action_kind = 'MERGED'
run('NEXT')
assert ad.action == merged
props.action_kind = 'ALL'
props.action_query = 'Walk'
run('PREV')
props.action_query = ''
props.clip_start, props.clip_end = 2, 4
props.loop_frames = 2
for mode in ('TRIM','REVERSE','LOOP','REDUCE'):
    run('SET','Walk')
    run(mode)
    result = ad.action
    assert result.name != 'Walk'
    if mode == 'TRIM':
        assert tuple(result.frame_range) == (2, 4)
    if mode == 'REVERSE':
        assert value(result, 0, 1) == 6
    if mode == 'LOOP':
        assert value(result, 0, 6) == 1
    if mode == 'REDUCE':
        assert len(curves(result)[0].keyframe_points) == 2
    assert value(bpy.data.actions['Walk'], 3, 6) == 594
addon.unregister()
print('PASS action library, batch channel isolation, clip edits')
