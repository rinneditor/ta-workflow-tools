# -*- coding: utf-8 -*-
"""3D 视图侧边栏 N 面板绘制。"""

from bpy.types import Panel
from .actions import draw_actions

from .utils import bone_selected, get_armature, get_current_model, get_physics_bone_names


def draw_warning(layout, text):
    layout.label(text=text, icon='ERROR')


def section_header(row, props, attr, label):
    icon = 'TRIA_DOWN' if getattr(props, attr) else 'TRIA_RIGHT'
    row.prop(props, attr, text=label, icon=icon, emboss=False)


def draw_selected_bones(box, context, max_rows=8):
    arm = context.active_object
    sel = [pb for pb in arm.pose.bones if bone_selected(pb)]
    box.separator()
    box.label(text="选中骨骼:", icon='BONE_DATA')
    if not sel:
        box.label(text="(无选中骨骼)", icon='BLANK1')
        return
    for pb in sel[:max_rows]:
        op = box.operator("dancetool.pick_bone", text=pb.name, icon='BONE_DATA')
        op.bone_name = pb.name
    if len(sel) > max_rows:
        box.label(text=f"…还有 {len(sel) - max_rows} 根", icon='BLANK1')


class VIEW3D_PT_dance_tools(Panel):
    bl_label = "TA工具箱"
    bl_idname = "VIEW3D_PT_dance_tools"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "TA工具箱"
    bl_options = {'HIDE_HEADER'}

    def draw(self, context):
        props = context.scene.dancetool
        lay = self.layout

        if get_armature(context):
            draw_actions(lay, context, section_header)

        # ---- 动画 ----
        box = lay.box()
        section_header(box.row(align=True), props, 'show_anim', "动画")
        if props.show_anim:
            arm = get_armature(context)
            if arm is None:
                draw_warning(box, "请先选择骨对象")
            else:
                ad = arm.animation_data
                act = ad.action if ad else None
                box.label(text=f"当前骨架: {arm.name}", icon='ARMATURE_DATA')
                if act is not None:
                    box.label(text=f"当前动作: {act.name}", icon='ACTION')
                else:
                    box.label(text="当前骨架没有动作", icon='INFO')
                col = box.column(align=True)
                col.operator("dancetool.repair_physics_anim", text="修复物理动画", icon='POSE_HLT')
                col.operator("dancetool.repair_character_anim", text="修复角色动画", icon='POSE_HLT')
                col.operator("dancetool.merge_anims", text="合并角色与物理动画", icon='NLA_PUSHDOWN')
                col.separator()
                col.operator("dancetool.fix_physics_anim", text="重烘焙物理动画", icon='POSE_HLT')
                col.operator("dancetool.fix_character_anim", text="重烘焙角色动画", icon='POSE_HLT')
                col.operator("dancetool.clear_bone_anim", text="清除骨骼动画", icon='X')
                col.operator("dancetool.bake_anim", text="烘焙骨骼动画", icon='ACTION')
                row = box.row(align=True)
                row.prop(props, "anim_speed")
                row.operator("dancetool.change_speed", text="应用变速")

        # ---- 材质 ----
        box = lay.box()
        section_header(box.row(align=True), props, 'show_mat', "材质")
        if props.show_mat:
            model = get_current_model(context)
            if model is None:
                draw_warning(box, "请先选择角色模型")
            else:
                box.label(text=f"当前角色模型: {model.name}", icon='OBJECT_DATAMODE')
            box.prop(props, "tex_source_dir")
            box.prop(props, "tex_export_dir")
            col = box.column(align=True)
            col.enabled = model is not None
            col.operator("dancetool.apply_materials", text="一键上材质", icon='MATERIAL')
            col.operator("dancetool.collect_textures", text="收集贴图到文件夹", icon='IMAGE_DATA')
            box.prop(props, 'tex_update_paths')
            row = box.row(align=True)
            row.operator("dancetool.render", text="渲染动画", icon='RENDER_ANIMATION').render_still = False
            row.operator("dancetool.render", text="渲染当前帧", icon='RENDER_STILL').render_still = True
            sub = box.box()
            sub.label(text="渲染设置", icon='SETTINGS')
            sub.prop(props, "render_engine", text="")
            row = sub.row(align=True)
            row.prop(props, "render_res_x")
            row.prop(props, "render_res_y")
            row = sub.row(align=True)
            row.prop(props, "render_fps")
            row.prop(props, "render_samples")
            sub.prop(props, "render_format", text="")
            if props.render_format == 'PNG':
                sub.prop(props, "render_transparent")
            else:
                sub.prop(props, "render_transparent", text="当前帧 PNG 透明背景")
            sub.prop(props, "render_out_dir")

        # ---- 物理 ----
        box = lay.box()
        section_header(box.row(align=True), props, 'show_phys', "物理")
        if props.show_phys:
            arm = get_armature(context)
            if arm is None:
                draw_warning(box, "请先选择骨架")
            else:
                box.label(text=f"当前骨架: {arm.name}", icon='ARMATURE_DATA')
                box.operator("dancetool.add_physics", text="添加物理效果", icon='PHYSICS')
                row = box.row(align=True)
                row.prop(props, "phys_stiffness")
                row.prop(props, "phys_damping")
                box.prop(props, "physics_auto_detect")
                box.prop(props, "physics_pattern",
                         text="补充过滤词" if props.physics_auto_detect else "骨骼名称过滤")
                count = len(get_physics_bone_names(context, arm))
                box.label(text=f"匹配物理骨骼：{count} 根", icon='BONE_DATA')
                col = box.column(align=True)
                col.operator("dancetool.select_physics_bones", text="选择物理骨骼",
                             icon='RESTRICT_SELECT_OFF')
                col.operator("dancetool.clear_physics_keys", text="清除物理骨骼关键帧",
                             icon='X')

        # ---- 骨骼关键帧批量移动 ----
        box = lay.box()
        section_header(box.row(align=True), props, 'show_kf', "骨骼关键帧批量移动")
        if props.show_kf:
            arm = get_armature(context)
            if arm is None or arm.mode != 'POSE':
                draw_warning(box, "请先选择骨架并进入姿态模式")
            else:
                box.label(text=f"当前骨架: {arm.name}", icon='ARMATURE_DATA')
                row = box.row(align=True)
                row.prop(props, "kf_offset")
                box.prop(props, "kf_only_selected")
                box.operator("dancetool.move_keyframes", text="批量移动关键帧",
                             icon='NLA_PUSHDOWN')
                draw_selected_bones(box, context)

        # ---- 骨骼 ----
        box = lay.box()
        section_header(box.row(align=True), props, 'show_bone', "骨骼")
        if props.show_bone:
            if get_armature(context) is None:
                draw_warning(box, "请先选择骨架")
            else:
                row = box.row(align=True)
                row.operator("dancetool.select_bones", text="全选").action = 'SELECT'
                row.operator("dancetool.select_bones", text="取消").action = 'DESELECT'
                row.operator("dancetool.select_bones", text="反选").action = 'INVERT'
                row = box.row(align=True)
                row.prop(props, "bone_search", text="", icon='ZOOM_SELECTED')
                row.operator("dancetool.bones_by_name", text="选择")
                box.operator("dancetool.clear_pose", text="清除选中骨骼姿态", icon='X')

        # ---- 网格 ----
        box = lay.box()
        section_header(box.row(align=True), props, 'show_mesh', "网格")
        if props.show_mesh:
            model = get_current_model(context)
            if model is None:
                draw_warning(box, "请先选择网格或骨架")
            else:
                box.label(text=f"当前角色模型: {model.name}", icon='OBJECT_DATAMODE')
            box.operator("dancetool.clear_shape_keys", text="清除角色形态键动画",
                         icon='SHAPEKEY_DATA')

