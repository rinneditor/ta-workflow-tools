# -*- coding: utf-8 -*-
"""Separate body and secondary-bone channels for layered imported animations."""
import bpy
from mathutils import Matrix

from .utils import bone_name_from_path, get_fcurve_collections, get_physics_bone_names


TRANSFORM_CHANNELS = {'location', 'rotation_quaternion', 'rotation_euler',
                      'rotation_axis_angle', 'scale'}


def transform_bone_name(curve):
    if curve.data_path.rsplit('.', 1)[-1] not in TRANSFORM_CHANNELS:
        return None
    return bone_name_from_path(curve.data_path)


def repair_animation_channels(context, arm, physics_only):
    """Always edit a copy of the owner's current slot; preserve NLA and source action."""
    ad = arm.animation_data
    if ad is None or ad.action is None:
        raise ValueError('当前骨架没有动作')
    if ad.use_tweak_mode:
        raise ValueError('请先退出 NLA 条带编辑模式，再修复当前动作')
    physical = set(get_physics_bone_names(context, arm))
    if not physical:
        raise ValueError('没有识别到物理骨骼，请开启自动识别或补充过滤词')
    source = ad.action
    cols = get_fcurve_collections(source, arm)
    if not cols:
        raise ValueError('当前动作槽位没有可处理的动画通道')
    animated = {transform_bone_name(fc) for col in cols for fc in col}
    animated.discard(None)
    animated &= {pb.name for pb in arm.pose.bones}
    keep = animated & physical if physics_only else animated - physical
    drop = animated - keep
    if not keep:
        raise ValueError('当前动作没有要保留的物理通道' if physics_only
                         else '当前动作没有要保留的角色通道')
    if not drop:
        return {'action': source, 'removed': 0, 'kept_bones': len(keep),
                'changed': False}

    old_slot = getattr(ad, 'action_slot', None)
    slot_handle = old_slot.handle if old_slot else None
    old_pose = {name: arm.pose.bones[name].matrix_basis.copy() for name in drop}
    repaired = source.copy()
    removed = 0
    try:
        repaired.name = source.name + ('_Physics修复' if physics_only else '_角色修复')
        ad.action = repaired
        if slot_handle is not None:
            ad.action_slot = next(s for s in repaired.slots if s.handle == slot_handle)
        for col in get_fcurve_collections(repaired, arm):
            for fc in list(col):
                if transform_bone_name(fc) in drop:
                    col.remove(fc)
                    removed += 1
        # Removing a curve leaves its last evaluated value on the PoseBone.
        # Reset only the removed category, then let lower NLA tracks evaluate it.
        for name in drop:
            arm.pose.bones[name].matrix_basis = Matrix.Identity(4)
        repaired['ta_repair_source'] = source.name
        repaired['ta_repair_kind'] = 'PHYSICS_ONLY' if physics_only else 'BODY_ONLY'
        context.scene.frame_set(context.scene.frame_current,
                                subframe=context.scene.frame_subframe)
        context.view_layer.update()
    except Exception:
        ad.action = source
        if old_slot is not None:
            ad.action_slot = old_slot
        for name, matrix in old_pose.items():
            arm.pose.bones[name].matrix_basis = matrix
        context.view_layer.update()
        bpy.data.actions.remove(repaired)
        raise
    # Preserve the original even if it has no NLA strip or other users.
    source.use_fake_user = True
    return {'action': repaired, 'removed': removed,
            'kept_bones': len(keep), 'changed': True}
