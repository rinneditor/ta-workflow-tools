# -*- coding: utf-8 -*-
"""动画操作符：清除骨骼动画、烘焙、变速、重烘焙物理/角色动画。"""

import math

import bpy
from bpy.types import Operator

from .animation_repair import repair_animation_channels
from .animation_merge import merge_nla_actions
from .animation_bake import bake_pose_action
from .utils import (
    bone_name_from_path,
    bone_selected,
    editable_action,
    get_armature,
    get_fcurve_collections,
    get_physics_bone_names,
    remove_fcurves,
)


class DANCETOOL_OT_clear_bone_anim(Operator):
    bl_idname = "dancetool.clear_bone_anim"
    bl_label = "清除骨骼动画"
    bl_description = "删除当前骨架动作里所有骨骼通道的关键帧曲线（不影响形态键和物体动画）"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return get_armature(context) is not None

    def execute(self, context):
        arm = context.active_object
        ad = arm.animation_data
        if ad is None or ad.action is None:
            self.report({'WARNING'}, "当前骨架没有动作")
            return {'CANCELLED'}
        def match(fc):
            return bone_name_from_path(fc.data_path) is not None

        if not any(match(fc) for col in get_fcurve_collections(ad.action, arm) for fc in col):
            self.report({'WARNING'}, '目标骨骼没有可清除的动画曲线')
            return {'CANCELLED'}
        removed = remove_fcurves(editable_action(arm), arm, match)
        self.report({'INFO'}, f"已删除 {removed} 条骨骼动画曲线")
        return {'FINISHED'}


class DANCETOOL_OT_bake_anim(Operator):
    bl_idname = "dancetool.bake_anim"
    bl_label = "烘焙骨骼动画"
    bl_description = "逐帧采样本地骨骼变换为新动作，保留现有约束，原动作保留"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.mode != 'EDIT'

    def execute(self, context):
        arm = context.active_object
        try:
            action, start, end = bake_pose_action(context, arm)
        except Exception as ex:
            self.report({'ERROR'}, f"烘焙失败: {ex}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"已烘焙 {start}-{end} 帧到 {action.name}，原动作与约束已保留")
        return {'FINISHED'}


class DANCETOOL_OT_merge_anims(Operator):
    bl_idname = "dancetool.merge_anims"
    bl_label = "合并角色与物理动画"
    bl_description = ("只将 NLA 中明确选中的两个动作条带按时间位置和混合方式合成为完整骨骼动作；"
                      "未选或选中数量不是两个时不执行，原动作保留、原条带静音；不含网格形态键")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.mode != 'EDIT' and arm.animation_data is not None \
            and len(arm.animation_data.nla_tracks) > 0

    def execute(self, context):
        arm = get_armature(context)
        try:
            action, start, end = merge_nla_actions(context, arm)
        except Exception as ex:
            self.report({'ERROR'}, f"动画合并失败: {ex}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"已合并为 {action.name}（{start}–{end} 帧），原动作保留、原条带已静音")
        return {'FINISHED'}


class DANCETOOL_OT_change_speed(Operator):
    bl_idname = "dancetool.change_speed"
    bl_label = "应用变速"
    bl_description = "整体缩放当前动作的时间：>1 加速、<1 减速（用于对齐音乐节拍）"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.animation_data is not None \
            and arm.animation_data.action is not None

    def execute(self, context):
        arm = context.active_object
        props = context.scene.dancetool
        speed = props.anim_speed
        if abs(speed - 1.0) < 1e-4:
            self.report({'WARNING'}, "速度倍率为 1，无需变速")
            return {'CANCELLED'}
        factor = 1.0 / speed
        times = [kp.co.x for col in get_fcurve_collections(arm.animation_data.action, arm)
                 for fc in col for kp in fc.keyframe_points]
        if not times or min(times) == max(times):
            self.report({'WARNING'}, '变速需要至少两个不同时间的关键帧')
            return {'CANCELLED'}
        start, end = min(times), max(times)
        action = editable_action(arm)
        count = 0
        for fcurves in get_fcurve_collections(action, arm):
            for fc in fcurves:
                if not len(fc.keyframe_points):
                    continue
                for kp in fc.keyframe_points:
                    left, right = kp.handle_left.copy(), kp.handle_right.copy()
                    kp.co.x = start + (kp.co.x - start) * factor
                    kp.handle_left = (start + (left.x - start) * factor, left.y)
                    kp.handle_right = (start + (right.x - start) * factor, right.y)
                fc.update()
                count += 1
        scn = context.scene
        scn.frame_end = max(scn.frame_start, math.ceil(start + (end - start) * factor))
        self.report({'INFO'}, f"已按 {speed:.2f}x 变速，缩放 {count} 条曲线")
        return {'FINISHED'}


def report_channel_repair(operator, context, physics_only):
    arm = get_armature(context)
    try:
        result = repair_animation_channels(context, arm, physics_only)
    except Exception as ex:
        operator.report({'ERROR'}, f"动画修复失败: {ex}")
        return {'CANCELLED'}
    if not result['changed']:
        operator.report({'INFO'}, '当前动作已经只包含目标骨骼的变换通道，无需重复修复')
    else:
        operator.report({'INFO'},
                        f"已生成 {result['action'].name}：保留 {result['kept_bones']} 根骨骼，"
                        f"移除 {result['removed']} 条覆盖通道，原动作已保留")
    return {'FINISHED'}


class DANCETOOL_OT_repair_physics_anim(Operator):
    bl_idname = "dancetool.repair_physics_anim"
    bl_label = "修复物理动画"
    bl_description = ("复制当前 Rib 等附属动画，只保留识别到的物理骨骼变换通道，"
                      "移除 Root/躯干等覆盖通道，让 NLA 下层角色动画生效；不会补全缺失动作")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.mode != 'EDIT' and arm.animation_data is not None \
            and arm.animation_data.action is not None

    def execute(self, context):
        return report_channel_repair(self, context, True)


class DANCETOOL_OT_repair_character_anim(Operator):
    bl_idname = "dancetool.repair_character_anim"
    bl_label = "修复角色动画"
    bl_description = ("复制当前基础角色动画，只保留非物理骨骼变换通道，"
                      "移除头发/衣摆等覆盖通道，让 NLA 下层物理动画生效；不会重定向骨架")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.mode != 'EDIT' and arm.animation_data is not None \
            and arm.animation_data.action is not None

    def execute(self, context):
        return report_channel_repair(self, context, False)


class DANCETOOL_OT_fix_physics_anim(Operator):
    bl_idname = "dancetool.fix_physics_anim"
    bl_label = "重烘焙物理动画"
    bl_description = ("对物理骨骼(匹配不到则用当前选中骨骼)逐帧采样本地变换到新动作，"
                      "保留原动作与现有约束；不会纠正骨骼映射或原动作错误")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.mode != 'EDIT' and arm.animation_data is not None \
            and arm.animation_data.action is not None

    def execute(self, context):
        arm = context.active_object
        names = get_physics_bone_names(context, arm)
        if not names:
            names = [pb.name for pb in arm.pose.bones if bone_selected(pb)]
        if not names:
            self.report({'WARNING'}, "没有匹配的物理骨骼，请先选中骨骼或修改关键字")
            return {'CANCELLED'}
        try:
            action, start, end = bake_pose_action(context, arm, names)
        except Exception as ex:
            self.report({'ERROR'}, f"重烘焙失败: {ex}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"已重烘焙 {len(names)} 根物理骨骼到 {action.name} ({start}-{end} 帧)，原动作保留")
        return {'FINISHED'}


class DANCETOOL_OT_fix_character_anim(Operator):
    bl_idname = "dancetool.fix_character_anim"
    bl_label = "重烘焙角色动画"
    bl_description = ("对非物理骨骼逐帧采样本地变换到新动作，保留原动作与现有约束；"
                      "物理骨骼通道不变，不会自动纠正错误动作")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.mode != 'EDIT' and arm.animation_data is not None \
            and arm.animation_data.action is not None

    def execute(self, context):
        arm = context.active_object
        skip = set(get_physics_bone_names(context, arm))
        targets = [pb for pb in arm.pose.bones if pb.name not in skip]
        if not targets:
            self.report({'WARNING'}, '没有非物理骨骼可烘焙，请检查过滤词')
            return {'CANCELLED'}
        try:
            action, start, end = bake_pose_action(context, arm, [pb.name for pb in targets])
        except Exception as ex:
            self.report({'ERROR'}, f"重烘焙失败: {ex}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"已重烘焙 {len(targets)} 根角色骨骼到 {action.name} ({start}-{end} 帧)，原动作保留")
        return {'FINISHED'}
