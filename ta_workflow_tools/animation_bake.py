# -*- coding: utf-8 -*-
"""Bake local pose channels into a copy while retaining live rig constraints."""
import bpy
from bpy_extras import anim_utils

from .utils import (
    bone_name_from_path, bone_selected, get_action_frame_range,
    get_fcurve_collections, set_bone_selected,
)


def _is_pose_channel(curve, targets):
    prop = curve.data_path.rsplit('.', 1)[-1]
    return bone_name_from_path(curve.data_path) in targets and (
        prop in {'location', 'rotation_euler', 'rotation_quaternion',
                 'rotation_axis_angle', 'scale'} or prop.startswith('bbone_'))


def bake_pose_action(context, arm, names=None):
    if arm.mode == 'EDIT':
        raise ValueError('请先退出骨架编辑模式')
    previous_ad = arm.animation_data
    if previous_ad and previous_ad.use_tweak_mode:
        raise ValueError('请先退出 NLA 条带编辑模式')
    targets = set(names) if names is not None else {pb.name for pb in arm.pose.bones}
    if not targets or any(name not in arm.pose.bones for name in targets):
        raise ValueError('没有有效的目标骨骼')
    source = previous_ad.action if previous_ad else None
    start, end = (get_action_frame_range(context, arm) if source else
                  (context.scene.frame_start, context.scene.frame_end))
    if end < start or end - start + 1 > 3000:
        raise ValueError('烘焙范围最多 3000 帧，请先裁剪动作')
    ad = arm.animation_data_create()
    # A partial bake cannot switch blend mode without changing unbaked channels.
    if names is not None and (ad.action_blend_type != 'REPLACE'
                              or abs(ad.action_influence - 1.0) > 1e-6):
        raise ValueError('部分骨骼重烘焙需要当前动作混合方式为替换，影响为 1')
    old_slot = getattr(ad, 'action_slot', None)
    old_settings = (ad.action_blend_type, ad.action_influence, ad.action_extrapolation)
    old_frame = (context.scene.frame_current, context.scene.frame_subframe)
    old_selection = {pb.name: bone_selected(pb) for pb in arm.pose.bones}
    old_active = arm.data.bones.active
    old_pose = {pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones}
    old_fake = source.use_fake_user if source else None
    result = source.copy() if source else bpy.data.actions.new(arm.name + '_烘焙')
    result.name = (source.name if source else arm.name) + '_重烘焙'
    success = False
    try:
        # Remove destination curves only: old subframe keys and modifiers must
        # not survive alongside already sampled values. Source stays attached.
        for col in get_fcurve_collections(result, arm):
            for fc in list(col):
                if _is_pose_channel(fc, targets):
                    col.remove(fc)
        for pb in arm.pose.bones:
            set_bone_selected(pb, pb.name in targets)
        options = dict(only_selected=True, do_pose=True, do_object=False,
                       do_visual_keying=False, do_constraint_clear=False,
                       do_parents_clear=False, do_clean=False)
        if hasattr(anim_utils, 'BakeOptions'):
            fields = anim_utils.BakeOptions.__dataclass_fields__
            for option in ('do_location', 'do_rotation', 'do_scale', 'do_bbone'):
                if option in fields:
                    options[option] = True
            if 'do_custom_props' in fields:
                options['do_custom_props'] = False
            baked = anim_utils.bake_action(
                arm, action=result, frames=range(start, end + 1),
                bake_options=anim_utils.BakeOptions(**options))
        else:
            baked = anim_utils.bake_action(
                arm, action=result, frames=range(start, end + 1), **options)
        if baked is None or ad.action != result:
            raise RuntimeError('没有生成骨骼动作')
        if old_slot is not None and ad.action_slot.handle != old_slot.handle:
            raise RuntimeError('烘焙动作槽位不匹配')
        count = 0
        for col in get_fcurve_collections(result, arm):
            for fc in col:
                if not _is_pose_channel(fc, targets):
                    continue
                for key in fc.keyframe_points:
                    key.interpolation = 'LINEAR'
                count += len(fc.keyframe_points)
        if not count:
            raise RuntimeError('没有生成骨骼关键帧')
        ad.action_blend_type = 'REPLACE'
        ad.action_influence = 1.0
        result['ta_bake_source'] = source.name if source else ''
        result['ta_bake_space'] = 'LOCAL_CONSTRAINTS_PRESERVED'
        result.use_fake_user = True
        if source:
            source.use_fake_user = True
        success = True
    finally:
        if not success:
            ad.action = source
            if old_slot is not None:
                ad.action_slot = old_slot
            ad.action_blend_type, ad.action_influence, ad.action_extrapolation = old_settings
            if source:
                source.use_fake_user = old_fake
            for name, matrix in old_pose.items():
                arm.pose.bones[name].matrix_basis = matrix
            bpy.data.actions.remove(result)
            if previous_ad is None:
                arm.animation_data_clear()
        for pb in arm.pose.bones:
            set_bone_selected(pb, old_selection[pb.name])
        arm.data.bones.active = old_active
        context.scene.frame_set(old_frame[0], subframe=old_frame[1])
        context.view_layer.update()
    return result, start, end
