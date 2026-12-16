# -*- coding: utf-8 -*-
"""网格操作符：清除形态关键帧。"""

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator

from .utils import collect_meshes, editable_action, get_fcurve_collections, get_current_model, remove_fcurves


class DANCETOOL_OT_clear_shape_keys(Operator):
    bl_idname = "dancetool.clear_shape_keys"
    bl_label = "清除形态关键帧"
    bl_description = "删除网格形态键的动画（MMD 表情/口型关键帧），保留形态键本身"
    bl_options = {'REGISTER', 'UNDO'}

    reset_values: BoolProperty(name="数值归零", default=True,
                               description="清除动画后把形态键中有动画的数值归零")

    @classmethod
    def poll(cls, context):
        return get_current_model(context) is not None

    def execute(self, context):
        meshes = collect_meshes(context)
        if not meshes:
            self.report({'WARNING'}, "没有可处理的网格")
            return {'CANCELLED'}
        removed_total = 0
        touched = 0
        for sk in {m.data.shape_keys for m in meshes if m.data.shape_keys}:
            ad = sk.animation_data
            if not ad or not ad.action:
                continue
            paths = {fc.data_path for col in get_fcurve_collections(ad.action, sk)
                     for fc in col if fc.data_path.startswith('key_blocks[')}
            if not paths:
                continue
            removed_total += remove_fcurves(editable_action(sk), sk, lambda fc: fc.data_path in paths)
            touched += 1
            if self.reset_values:
                for kb in sk.key_blocks:
                    if kb.path_from_id('value') in paths:
                        kb.value = 0.0
        if not touched:
            self.report({'WARNING'}, "当前角色没有形态键动画")
            return {'CANCELLED'}
        self.report({'INFO'}, f"已清除 {touched} 组形态键的 {removed_total} 条曲线")
        return {'FINISHED'}
