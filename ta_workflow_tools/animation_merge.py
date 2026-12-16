# -*- coding: utf-8 -*-
"""Bake two NLA clips into a standalone pose action, preserving their source data."""
import math
import json

import bpy
from bpy_extras import anim_utils
from mathutils import Matrix

from .utils import get_fcurve_collections


def find_merge_strips(arm):
    ad = arm.animation_data
    if ad is None:
        raise ValueError('当前骨架没有 NLA 动画')
    if ad.use_tweak_mode:
        raise ValueError('请先退出 NLA 条带编辑模式')
    selected = [(track, strip) for track in ad.nla_tracks
                for strip in track.strips if strip.select]
    if len(selected) != 2:
        raise ValueError(f'请在 NLA 中明确选中两个动作条带（当前选中 {len(selected)} 个）')
    if any(strip.type != 'CLIP' or strip.action is None for _, strip in selected):
        raise ValueError('选中的两个条带都必须是普通动作条带')
    return selected


def merge_nla_actions(context, arm, pairs=None):
    pairs = find_merge_strips(arm) if pairs is None else pairs
    if len(pairs) != 2:
        raise ValueError('需要两个 NLA 动作条带')
    ad = arm.animation_data
    if ad.use_tweak_mode:
        raise ValueError('请先退出 NLA 条带编辑模式')
    if arm.mode == 'EDIT':
        raise ValueError('请先退出骨架编辑模式')
    selected_tracks = {track.as_pointer() for track, _ in pairs}
    if any(track.is_solo and track.as_pointer() not in selected_tracks
           for track in ad.nla_tracks):
        raise ValueError('其他 NLA 轨道正在独奏，请先取消独奏再合并')
    for _, strip in pairs:
        if strip.type != 'CLIP' or strip.action is None:
            raise ValueError('只能合并普通动作条带')
        if hasattr(strip, 'action_slot') and strip.action.is_action_layered and strip.action_slot is None:
            raise ValueError(f'{strip.name} 没有绑定动作槽位')
    start = math.floor(min(strip.frame_start for _, strip in pairs))
    end = math.ceil(max(strip.frame_end for _, strip in pairs))
    if end < start or end - start > 3000:
        raise ValueError('合并范围最多 3000 帧，请先裁剪或调整条带位置')

    chosen = {strip.as_pointer() for _, strip in pairs}
    source_names = [strip.action.name for _, strip in pairs]
    old_action = ad.action
    old_slot = getattr(ad, 'action_slot', None)
    old_settings = (ad.action_blend_type, ad.action_influence,
                    ad.action_extrapolation, ad.use_nla)
    old_frame = (context.scene.frame_current, context.scene.frame_subframe)
    old_pose = {pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones}
    old_tracks = [(track, track.mute, track.is_solo) for track in ad.nla_tracks]
    old_strips = [(strip, strip.mute) for track in ad.nla_tracks for strip in track.strips]
    result = bpy.data.actions.new(' + '.join(source_names) + '_合并')
    success = False
    try:
        # Evaluate only the requested pair, with all timing/blend/influence intact.
        ad.action = None
        ad.use_nla = True
        for track in ad.nla_tracks:
            track.is_solo = False
            track.mute = not any(strip.as_pointer() in chosen for strip in track.strips)
            for strip in track.strips:
                strip.mute = strip.as_pointer() not in chosen
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        context.scene.frame_set(start)
        context.view_layer.update()

        # Keep existing constraints: bake local NLA transforms to avoid applying
        # constraint results twice when the new action is played on the same rig.
        options_kwargs = dict(only_selected=False, do_pose=True, do_object=False,
                              do_visual_keying=False, do_constraint_clear=False,
                              do_parents_clear=False, do_clean=False)
        if hasattr(anim_utils, 'BakeOptions'):
            fields = anim_utils.BakeOptions.__dataclass_fields__
            for option in ('do_location', 'do_rotation', 'do_scale', 'do_bbone'):
                if option in fields:
                    options_kwargs[option] = True
            if 'do_custom_props' in fields:
                options_kwargs['do_custom_props'] = False
            options = anim_utils.BakeOptions(**options_kwargs)
            baked = anim_utils.bake_action(arm, action=result,
                                          frames=range(start, end + 1), bake_options=options)
        else:
            # Blender 3.6 exposes the same bake flags directly as keyword arguments.
            baked = anim_utils.bake_action(arm, action=result,
                                          frames=range(start, end + 1), **options_kwargs)
        if baked is None or not any(len(col) for col in get_fcurve_collections(result, arm)):
            raise RuntimeError('没有生成骨骼关键帧')
        for col in get_fcurve_collections(result, arm):
            for curve in col:
                for key in curve.keyframe_points:
                    key.interpolation = 'LINEAR'
        result['ta_merge_sources'] = json.dumps(source_names, ensure_ascii=False)
        result['ta_merge_frame_range'] = [start, end]
        result.use_fake_user = True
        success = True
    finally:
        for track, muted, solo in old_tracks:
            track.mute = muted
            track.is_solo = solo
        for strip, muted in old_strips:
            strip.mute = muted
        ad.use_nla = old_settings[3]
        if success:
            # Avoid double playback; sources remain as recoverable NLA strips.
            for track, strip in pairs:
                strip.mute = True
                track.is_solo = False
            ad.action = result
            ad.action_blend_type = 'REPLACE'
            ad.action_influence = 1.0
            ad.action_extrapolation = 'HOLD'
            if old_action is not None:
                old_action.use_fake_user = True
        else:
            ad.action = old_action
            if old_slot is not None:
                ad.action_slot = old_slot
            ad.action_blend_type, ad.action_influence, ad.action_extrapolation = old_settings[:3]
            for name, matrix in old_pose.items():
                arm.pose.bones[name].matrix_basis = matrix
            bpy.data.actions.remove(result)
        context.scene.frame_set(old_frame[0], subframe=old_frame[1])
        context.view_layer.update()
    return result, start, end
