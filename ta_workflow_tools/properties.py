# -*- coding: utf-8 -*-
"""场景属性组。"""

from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    StringProperty,
)
from bpy.types import PropertyGroup


class DANCETOOL_Properties(PropertyGroup):
    # 分区折叠状态（默认全部展开，和参考图一致）
    show_anim: BoolProperty(default=True)
    show_mat: BoolProperty(default=True)
    show_phys: BoolProperty(default=True)
    show_kf: BoolProperty(default=True)
    show_bone: BoolProperty(default=True)
    show_mesh: BoolProperty(default=True)

    show_manager: BoolProperty(default=True)
    show_edit: BoolProperty(default=False)
    action_query: StringProperty(name="搜索动作")
    action_kind: EnumProperty(name="类别", items=[
        ('ALL', '全部', ''), ('BODY', '角色', ''), ('RIB', '物理', ''), ('MERGED', '已合并', '')])
    clip_start: IntProperty(name="起帧", default=1)
    clip_end: IntProperty(name="止帧", default=30)
    loop_frames: IntProperty(name="过渡帧", default=8, min=1)
    tolerance: FloatProperty(name="曲线误差", default=0.001, min=0, precision=5)

    # 材质 / 贴图
    tex_source_dir: StringProperty(name="贴图所在目录", subtype='DIR_PATH',
                                   description="一键上材质时查找导出贴图的目录")
    tex_export_dir: StringProperty(name="自定义导出目录", subtype='DIR_PATH',
                                   description="收集贴图时的导出目录；留空则使用 .blend 同级 textures 文件夹")
    tex_update_paths: BoolProperty(name="更新贴图路径", default=True,
                                   description="导出后把贴图路径改指向导出的新文件")

    # 渲染
    render_engine: EnumProperty(name="渲染引擎",
                                items=[('EEVEE', "EEVEE", "实时引擎"),
                                       ('CYCLES', "Cycles", "光线追踪引擎")],
                                default='EEVEE')
    render_res_x: IntProperty(name="宽", default=1920, min=16)
    render_res_y: IntProperty(name="高", default=1080, min=16)
    render_fps: IntProperty(name="帧率", default=30, min=1)
    render_samples: IntProperty(name="采样", default=64, min=1)
    render_transparent: BoolProperty(name="透明背景", default=False)
    render_out_dir: StringProperty(name="输出目录", subtype='DIR_PATH',
                                   description="渲染结果保存目录；留空则保存到 .blend 同级目录")
    render_format: EnumProperty(name="输出格式",
                                items=[('MP4', "MP4 视频", "H.264 编码视频"),
                                       ('PNG', "PNG 序列", "PNG 图片序列（支持透明）")],
                                default='MP4')

    # 物理
    physics_auto_detect: BoolProperty(name="自动识别物理骨骼", default=True,
                                      description="按常见命名识别头发、衣摆、裙摆等骨骼（支持鸣潮）；过滤词可补充匹配，关闭后仅使用过滤词")
    physics_pattern: StringProperty(name="骨骼名称过滤", default="物理|physics",
                                    description="自动识别开启时补充匹配；关闭时只按这些关键字匹配，用 | 分隔，不区分大小写")
    phys_stiffness: FloatProperty(name="弹簧硬度", default=8.0, min=0.1, max=200.0,
                                  description="弹簧物理的刚度，越大越硬（裙摆/头发摆动幅度越小）")
    phys_damping: FloatProperty(name="弹簧阻尼", default=0.7, min=0.0, max=1.0,
                                description="弹簧物理的阻尼，越大越快停止晃动")

    # 动画变速
    anim_speed: FloatProperty(name="速度倍率", default=1.0, min=0.05, max=20.0,
                              description="大于 1 加速，小于 1 减速（只影响当前骨架的当前动作）")

    # 关键帧批量移动
    kf_offset: IntProperty(name="帧偏移", default=10,
                           description="关键帧整体移动的帧数，正数后移、负数前移")
    kf_only_selected: BoolProperty(name="仅选中骨骼", default=True,
                                   description="开启后只移动姿态模式下选中的骨骼")

    # 骨骼
    bone_search: StringProperty(name="骨骼名称", default="",
                                description="按名称关键字选择骨骼")
