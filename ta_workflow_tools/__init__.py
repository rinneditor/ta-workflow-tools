# -*- coding: utf-8 -*-
# TA工具箱 (TA Toolkit)
# 面板位置: 3D视图 > 侧边栏(N) > TA工具箱
# 兼容: Blender 3.6 ~ 5.x (保留旧版动作 API 分支)
#
# 本插件是多文件包：请通过 偏好设置 → 插件/扩展 → 右上角 ▼ → 从磁盘安装，
# 不能在 Blender 文本编辑器里对单个文件 Run Script。
#
# 模块结构:
#   utils.py        通用工具函数（骨架/动作 FCurve/贴图导出/渲染设置）
#   properties.py   场景属性组
#   ops_anim.py     动画: 清除/烘焙/变速/重烘焙物理、角色动画
#   animation_bake.py 动画安全烘焙：复制动作、本地采样、失败恢复
#   ops_material.py 材质: 收集贴图到文件夹、一键渲染
#   ops_physics.py  物理: 选择物理骨骼/清除物理关键帧/添加物理效果(操作符)
#   ops_bones.py    骨骼/关键帧: 批量移动关键帧/选择/清除姿态
#   ops_mesh.py     网格: 清除形态关键帧
#   physics.py      添加物理效果的具体实现（刚体弹簧链 → 烘焙新动作）
#   panel.py        N 面板绘制

bl_info = {
    "name": "TA工具箱",
    "author": "rinneditor",
    "version": (1, 3, 0),
    "blender": (3, 6, 0),
    "location": "3D视图 > 侧边栏(N面板) > TA工具箱",
    "description": "MMD/舞蹈动画工作流辅助：动画清理/烘焙/变速、一键收集贴图与渲染、物理骨骼关键帧清理、骨骼关键帧批量移动、形态键动画清除",
    "category": "Animation",
}

import bpy
from bpy.props import PointerProperty

from .properties import DANCETOOL_Properties
from .ops_anim import (
    DANCETOOL_OT_merge_anims,
    DANCETOOL_OT_repair_physics_anim,
    DANCETOOL_OT_repair_character_anim,
    DANCETOOL_OT_clear_bone_anim,
    DANCETOOL_OT_bake_anim,
    DANCETOOL_OT_change_speed,
    DANCETOOL_OT_fix_physics_anim,
    DANCETOOL_OT_fix_character_anim,
)
from .ops_material import (
    DANCETOOL_OT_apply_materials,
    DANCETOOL_OT_collect_textures,
    DANCETOOL_OT_render,
)
from .ops_physics import (
    DANCETOOL_OT_select_physics_bones,
    DANCETOOL_OT_clear_physics_keys,
    DANCETOOL_OT_add_physics,
)
from .ops_bones import (
    DANCETOOL_OT_move_keyframes,
    DANCETOOL_OT_select_bones,
    DANCETOOL_OT_bones_by_name,
    DANCETOOL_OT_clear_pose,
    DANCETOOL_OT_pick_bone,
)
from .ops_mesh import DANCETOOL_OT_clear_shape_keys
from .actions import TA_OT_actions
from .panel import VIEW3D_PT_dance_tools

# 注册顺序 = 面板分区展示无关，但保持与旧版一致
classes = (
    DANCETOOL_Properties,
    TA_OT_actions,
    DANCETOOL_OT_clear_bone_anim,
    DANCETOOL_OT_bake_anim,
    DANCETOOL_OT_change_speed,
    DANCETOOL_OT_repair_physics_anim,
    DANCETOOL_OT_merge_anims,
    DANCETOOL_OT_repair_character_anim,
    DANCETOOL_OT_fix_physics_anim,
    DANCETOOL_OT_fix_character_anim,
    DANCETOOL_OT_collect_textures,
    DANCETOOL_OT_apply_materials,
    DANCETOOL_OT_render,
    DANCETOOL_OT_select_physics_bones,
    DANCETOOL_OT_clear_physics_keys,
    DANCETOOL_OT_add_physics,
    DANCETOOL_OT_move_keyframes,
    DANCETOOL_OT_select_bones,
    DANCETOOL_OT_bones_by_name,
    DANCETOOL_OT_clear_pose,
    DANCETOOL_OT_pick_bone,
    DANCETOOL_OT_clear_shape_keys,
    VIEW3D_PT_dance_tools,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.dancetool = PointerProperty(type=DANCETOOL_Properties)


def unregister():
    del bpy.types.Scene.dancetool
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
