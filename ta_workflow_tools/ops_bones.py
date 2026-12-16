# -*- coding: utf-8 -*-
"""骨骼/关键帧操作符：批量移动关键帧、全选/反选、按名选择、清除姿态、点选骨骼。"""

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator

from .utils import (
    bone_name_from_path,
    bone_selected,
    editable_action,
    ensure_pose_mode,
    get_action_frame_range,
    get_armature,
    get_fcurve_collections,
    set_bone_selected,
)


class DANCETOOL_OT_move_keyframes(Operator):
    bl_idname = "dancetool.move_keyframes"
    bl_label = "批量移动关键帧"
    bl_description = "把（选中/全部）骨骼的关键帧整体沿时间轴移动指定帧数"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.mode == 'POSE'

    def execute(self, context):
        arm = context.active_object
        props = context.scene.dancetool
        ad = arm.animation_data
        if ad is None or ad.action is None:
            self.report({'WARNING'}, "当前骨架没有动作")
            return {'CANCELLED'}
        offset = props.kf_offset
        if offset == 0:
            self.report({'WARNING'}, "帧偏移为 0，无需移动")
            return {'CANCELLED'}
        only_sel = props.kf_only_selected
        sel = None
        if only_sel:
            sel = {pb.name for pb in arm.pose.bones if bone_selected(pb)}
            if not sel:
                self.report({'WARNING'}, "请先选中要移动的骨骼（或关闭“仅选中骨骼”）")
                return {'CANCELLED'}
        if not any(len(fc.keyframe_points) and (name := bone_name_from_path(fc.data_path)) is not None
                   and (not only_sel or name in sel)
                   for col in get_fcurve_collections(ad.action, arm) for fc in col):
            self.report({'WARNING'}, '目标骨骼没有可移动的关键帧')
            return {'CANCELLED'}
        moved = 0
        action = editable_action(arm)
        for fcurves in get_fcurve_collections(action, arm):
            for fc in fcurves:
                bn = bone_name_from_path(fc.data_path)
                if not len(fc.keyframe_points) or bn is None or (only_sel and bn not in sel):
                    continue
                for kp in fc.keyframe_points:
                    left, right = kp.handle_left.copy(), kp.handle_right.copy()
                    kp.co.x += offset
                    kp.handle_left = (left.x + offset, left.y)
                    kp.handle_right = (right.x + offset, right.y)
                fc.update()
                moved += 1
        scn = context.scene
        _, end = get_action_frame_range(context, arm)
        if scn.frame_end < end:
            scn.frame_end = end
        self.report({'INFO'}, f"已移动 {moved} 条曲线（{offset:+d} 帧）")
        return {'FINISHED'}


class DANCETOOL_OT_select_bones(Operator):
    bl_idname = "dancetool.select_bones"
    bl_label = "选择骨骼"
    bl_description = "全选 / 取消全选 / 反选 骨骼"
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(name="方式",
                         items=[('SELECT', "全选", ""),
                                ('DESELECT', "取消全选", ""),
                                ('INVERT', "反选", "")],
                         default='SELECT')

    @classmethod
    def poll(cls, context):
        return get_armature(context) is not None

    def execute(self, context):
        arm = context.active_object
        ensure_pose_mode(context, arm)
        bpy.ops.pose.select_all(action=self.action)
        return {'FINISHED'}


class DANCETOOL_OT_bones_by_name(Operator):
    bl_idname = "dancetool.bones_by_name"
    bl_label = "按名称选择"
    bl_description = "选中名称包含关键字的骨骼（不区分大小写）"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return get_armature(context) is not None

    def execute(self, context):
        arm = context.active_object
        props = context.scene.dancetool
        kw = props.bone_search.strip().lower()
        if not kw:
            self.report({'WARNING'}, "请先在输入框填写骨骼名称关键字")
            return {'CANCELLED'}
        matches = [pb for pb in arm.pose.bones if kw in pb.name.lower()]
        if not matches:
            self.report({'WARNING'}, f"没有找到名称包含“{props.bone_search.strip()}”的骨骼")
            return {'CANCELLED'}
        ensure_pose_mode(context, arm)
        bpy.ops.pose.select_all(action='DESELECT')
        for pb in matches:
            set_bone_selected(pb, True)
        arm.data.bones.active = matches[0].bone
        self.report({'INFO'}, f"已选中 {len(matches)} 根骨骼")
        return {'FINISHED'}


class DANCETOOL_OT_clear_pose(Operator):
    bl_idname = "dancetool.clear_pose"
    bl_label = "清除骨骼姿态"
    bl_description = "把选中骨骼的位移/旋转/缩放复位"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return get_armature(context) is not None

    def execute(self, context):
        arm = context.active_object
        ensure_pose_mode(context, arm)
        targets = [pb for pb in arm.pose.bones if bone_selected(pb)]
        if not targets:
            self.report({'WARNING'}, '请先选中要复位的骨骼')
            return {'CANCELLED'}
        for pb in targets:
            pb.location = (0.0, 0.0, 0.0)
            if pb.rotation_mode == 'QUATERNION':
                pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            elif pb.rotation_mode == 'AXIS_ANGLE':
                pb.rotation_axis_angle = (0.0, 1.0, 0.0, 0.0)
            else:
                pb.rotation_euler = (0.0, 0.0, 0.0)
            pb.scale = (1.0, 1.0, 1.0)
        self.report({'INFO'}, f"已复位 {len(targets)} 根骨骼")
        return {'FINISHED'}


class DANCETOOL_OT_pick_bone(Operator):
    bl_idname = "dancetool.pick_bone"
    bl_label = "选中该骨骼"
    bl_description = "只选中这根骨骼并设为活动骨骼"
    bl_options = {'REGISTER', 'UNDO'}

    bone_name: StringProperty()

    @classmethod
    def poll(cls, context):
        return get_armature(context) is not None

    def execute(self, context):
        arm = context.active_object
        ensure_pose_mode(context, arm)
        pb = arm.pose.bones.get(self.bone_name)
        if pb is None:
            self.report({'WARNING'}, f"找不到骨骼: {self.bone_name}")
            return {'CANCELLED'}
        bpy.ops.pose.select_all(action='DESELECT')
        set_bone_selected(pb, True)
        arm.data.bones.active = pb.bone
        return {'FINISHED'}
