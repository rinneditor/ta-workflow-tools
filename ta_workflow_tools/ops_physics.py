# -*- coding: utf-8 -*-
"""物理操作符：选择物理骨骼、清除物理骨骼关键帧、添加物理效果。"""

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator

from .physics import run_physics
from .utils import (
    bone_name_from_path,
    bone_selected,
    editable_action,
    ensure_pose_mode,
    get_armature,
    get_fcurve_collections,
    get_physics_bone_names,
    remove_fcurves,
    set_bone_selected,
)


class DANCETOOL_OT_select_physics_bones(Operator):
    bl_idname = "dancetool.select_physics_bones"
    bl_label = "选择物理骨骼"
    bl_description = "根据自动识别及补充过滤词选中物理骨骼；关闭自动识别时仅按过滤词匹配"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return get_armature(context) is not None

    def execute(self, context):
        arm = context.active_object
        names = get_physics_bone_names(context, arm)
        matches = [arm.pose.bones[name] for name in names]
        if not matches:
            self.report({'WARNING'}, "没有识别到物理骨骼，请补充过滤词或手动选中骨骼")
            return {'CANCELLED'}
        ensure_pose_mode(context, arm)
        bpy.ops.pose.select_all(action='DESELECT')
        for pb in matches:
            set_bone_selected(pb, True)
        arm.data.bones.active = matches[0].bone
        self.report({'INFO'}, f"已选中 {len(matches)} 根物理骨骼")
        return {'FINISHED'}


class DANCETOOL_OT_clear_physics_keys(Operator):
    bl_idname = "dancetool.clear_physics_keys"
    bl_label = "清除物理骨骼关键帧"
    bl_description = "删除自动识别及过滤词匹配的物理骨骼关键帧；匹配不到时使用当前选中骨骼"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return get_armature(context) is not None

    def execute(self, context):
        arm = context.active_object
        names = set(get_physics_bone_names(context, arm))
        if not names:
            names = {pb.name for pb in arm.pose.bones if bone_selected(pb)}
        if not names:
            self.report({'WARNING'}, "没有可处理的物理骨骼（关键字不匹配且未选中骨骼）")
            return {'CANCELLED'}
        ad = arm.animation_data
        if ad is None or ad.action is None:
            self.report({'WARNING'}, "当前骨架没有动作")
            return {'CANCELLED'}

        def match(fc):
            bn = bone_name_from_path(fc.data_path)
            return bn is not None and bn in names

        if not any(match(fc) for col in get_fcurve_collections(ad.action, arm) for fc in col):
            self.report({'WARNING'}, '目标骨骼没有可清除的动画曲线')
            return {'CANCELLED'}
        removed = remove_fcurves(editable_action(arm), arm, match)
        self.report({'INFO'}, f"已删除 {len(names)} 根骨骼上的 {removed} 条关键帧曲线")
        return {'FINISHED'}


class DANCETOOL_OT_add_physics(Operator):
    bl_idname = "dancetool.add_physics"
    bl_label = "添加物理效果"
    bl_description = ("给选中骨骼(未选则按物理关键字)添加刚体弹簧链物理，"
                      "模拟结果烘焙为新动作；可保留网格刚体、约束和跟随目标")
    bl_options = {'REGISTER', 'UNDO'}

    keep_helpers: BoolProperty(name="保留刚体与约束", default=False,
                               description="保留实时物理，链根部使用本次采样的动画；默认烘焙后清理辅助物体")

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm is not None and arm.animation_data is not None \
            and arm.animation_data.action is not None

    def execute(self, context):
        return run_physics(self, context)
