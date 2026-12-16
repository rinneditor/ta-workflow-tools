# -*- coding: utf-8 -*-
"""通用工具函数：骨架/网格/动作 FCurve/贴图导出/渲染设置。"""

import ast
import math
import os
import re
import shutil

import bpy

# ------------------------------------------------------------------
# 通用工具
# ------------------------------------------------------------------

EXT2FMT = {
    '.png': 'PNG',
    '.jpg': 'JPEG',
    '.jpeg': 'JPEG',
    '.tga': 'TARGA',
    '.bmp': 'BMP',
    '.tif': 'TIFF',
    '.tiff': 'TIFF',
    '.exr': 'OPEN_EXR',
    '.hdr': 'HDR',
    '.webp': 'WEBP',
}


def get_armature(context):
    obj = context.active_object
    if obj is not None and obj.type == 'ARMATURE':
        return obj
    return None


def iter_descendants(obj):
    for child in obj.children:
        yield child
        for sub in iter_descendants(child):
            yield sub


def get_current_model(context):
    """活动网格；若选中的是骨架则返回其第一个网格子级（角色模型）。"""
    obj = context.active_object
    if obj is None:
        return None
    if obj.type == 'MESH':
        return obj
    if obj.type == 'ARMATURE':
        for child in iter_descendants(obj):
            if child.type == 'MESH':
                return child
    return None


def collect_meshes(context):
    """当前角色相关的全部网格（骨架则取其所有网格子级）。"""
    obj = context.active_object
    if obj is None:
        return []
    if obj.type == 'MESH':
        if obj.parent is not None and obj.parent.type == 'ARMATURE':
            return [c for c in iter_descendants(obj.parent) if c.type == 'MESH']
        return [obj]
    if obj.type == 'ARMATURE':
        return [c for c in iter_descendants(obj) if c.type == 'MESH']
    return []


def get_fcurve_collections(action, owner):
    """只访问 owner 当前绑定的动作槽位，绝不回退到其他对象的槽位。"""
    cols = []
    if action is None:
        return cols
    ad = owner.animation_data
    slot = getattr(ad, 'action_slot', None)
    if hasattr(action, "layers") and len(action.layers):
        if slot is None:
            return cols
        for layer in action.layers:
            for strip in layer.strips:
                if getattr(strip, "type", 'KEYFRAME') == 'KEYFRAME':
                    for bag in strip.channelbags:
                        if bag.slot_handle == slot.handle:
                            cols.append(bag.fcurves)
        return cols
    if not cols and hasattr(action, "fcurves"):
        cols.append(action.fcurves)
    return cols


def editable_action(owner):
    """编辑前复制共享/链接动作，保留当前槽位绑定。"""
    ad = owner.animation_data
    if ad is None or ad.action is None:
        return None
    action = ad.action
    if action.library or action.users > 1:
        slot = getattr(ad, 'action_slot', None)
        handle = slot.handle if slot else None
        action = action.copy()
        ad.action = action
        if handle is not None:
            ad.action_slot = next(s for s in action.slots if s.handle == handle)
    return action


def remove_fcurves(action, owner, match_fn):
    removed = 0
    for fcurves in get_fcurve_collections(action, owner):
        targets = [fc for fc in fcurves if match_fn(fc)]
        for fc in targets:
            fcurves.remove(fc)
            removed += 1
    return removed


def bone_name_from_path(data_path):
    if not data_path.startswith('pose.bones['):
        return None
    match = re.match(r'pose\.bones\[("(?:\\.|[^"\\])*")\]', data_path)
    if match:
        return ast.literal_eval(match.group(1))
    return None


def ensure_pose_mode(context, armature):
    if armature.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')


def bone_selected(pb):
    return pb.select if bpy.app.version >= (5, 0, 0) else pb.bone.select


def set_bone_selected(pb, value):
    if bpy.app.version >= (5, 0, 0):
        pb.select = value
    else:
        pb.bone.select = value


def physics_name_patterns(props):
    raw = props.physics_pattern.replace('，', '|').replace(',', '|')
    return [p.strip().lower() for p in raw.split('|') if p.strip()]


def is_physics_bone_name(name):
    """按常见辅助骨骼命名识别候选；不把整个 Bone_ 或 Bip001 骨架算作物理。"""
    # Namespaces and CamelCase are common in imported game rigs.
    name = re.sub(r'([a-z])([A-Z])', r'\1_\2', name).lower()
    if any(word in name for word in ('物理', '头发', '髪', '裙', '衣摆', '飘带')):
        return True
    return bool(re.search(
        r'(?:^|[^a-z0-9])(?:hair|piao|skirt|ribbon|cloth|cape|tail|'
        r'physics|phys|jiggle|spring)(?=[^a-z]|$)', name))


def get_physics_bone_names(context, arm):
    props = context.scene.dancetool
    pats = physics_name_patterns(props)
    automatic = props.physics_auto_detect
    return [pb.name for pb in arm.pose.bones
            if (automatic and is_physics_bone_name(pb.name))
            or any(p in pb.name.lower() for p in pats)]


def get_action_frame_range(context, arm):
    cols = get_fcurve_collections(arm.animation_data.action, arm)
    times = [kp.co.x for col in cols for fc in col for kp in fc.keyframe_points]
    start, end = (math.floor(min(times)), math.ceil(max(times))) if times else (0, 0)
    if end <= start:
        start, end = context.scene.frame_start, context.scene.frame_end
    return start, end


def sanitize_filename(name):
    bad = '\\/:*?"<>|'
    return "".join(("_" if c in bad else c) for c in name).strip() or "texture"


def gather_images(meshes):
    imgs = []
    seen = set()
    visited = set()

    def visit(tree):
        if tree.as_pointer() in visited:
            return
        visited.add(tree.as_pointer())
        for node in tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image is not None:
                key = node.image.as_pointer()
                if key not in seen:
                    seen.add(key)
                    imgs.append(node.image)
            elif node.type == 'GROUP' and node.node_tree:
                visit(node.node_tree)

    for m in meshes:
        for slot in m.material_slots:
            mat = slot.material
            if mat is None or mat.node_tree is None:
                continue
            visit(mat.node_tree)
    return imgs


def export_image(img, target_dir):
    """无覆盖导出；保留图像原路径/格式，失败向调用者报告原因。"""
    if img.source in {'TILED', 'MOVIE', 'SEQUENCE', 'VIEWER'}:
        raise ValueError('暂不支持 UDIM、视频、序列或 Viewer 图像')
    src_name = img.filepath or img.name
    ext = os.path.splitext(src_name)[1].lower()
    if ext not in EXT2FMT:
        ext = '.exr' if img.is_float else '.png'
    base = sanitize_filename(os.path.splitext(os.path.basename(src_name))[0])
    out = os.path.join(target_dir, base + ext)
    suffix = 1
    while os.path.exists(out):
        out = os.path.join(target_dir, f'{base}_{suffix:03d}{ext}')
        suffix += 1
    # 独占创建以避免意外覆盖已存在文件。
    with open(out, 'xb') as dest:
        if img.packed_file:
            dest.write(img.packed_file.data)
        elif img.source == 'FILE' and not img.is_dirty and img.filepath:
            src = bpy.path.abspath(img.filepath, library=img.library)
            try:
                with open(src, 'rb') as source:
                    shutil.copyfileobj(source, dest)
            except Exception:
                dest.close()
                os.remove(out)
                raise
        else:
            old_path, old_fmt = img.filepath_raw, img.file_format
            dest.close()
            try:
                img.filepath_raw = out
                img.file_format = EXT2FMT[ext]
                img.save()
            except Exception:
                os.remove(out)
                raise
            finally:
                img.filepath_raw, img.file_format = old_path, old_fmt
    return out


def apply_render_settings(scene, props, still=False):
    if props.render_engine == 'CYCLES':
        scene.render.engine = 'CYCLES'
        scene.cycles.samples = props.render_samples
        scene.cycles.use_denoising = True
    else:
        for eid in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
            try:
                scene.render.engine = eid
                break
            except TypeError:
                continue
        else:
            raise RuntimeError('当前 Blender 无可用的 EEVEE 引擎')
        scene.eevee.taa_render_samples = props.render_samples

    scene.render.resolution_x = props.render_res_x
    scene.render.resolution_y = props.render_res_y
    scene.render.resolution_percentage = 100
    scene.render.fps = props.render_fps
    scene.render.fps_base = 1.0

    out = props.render_out_dir.strip()
    if out:
        scene.render.filepath = os.path.join(bpy.path.abspath(out), "dance_").replace("\\", "/")
    else:
        scene.render.filepath = "//dance_"

    scene.render.use_file_extension = True
    if still:
        scene.render.filepath += f'{scene.frame_current:04d}'
    ims = scene.render.image_settings
    if hasattr(ims, 'media_type'):
        ims.media_type = 'VIDEO' if props.render_format == 'MP4' and not still else 'IMAGE'
    if props.render_format == 'MP4' and not still:
        ims.file_format = 'FFMPEG'
        scene.render.film_transparent = False
        scene.render.ffmpeg.format = 'MPEG4'
        scene.render.ffmpeg.codec = 'H264'
        scene.render.ffmpeg.audio_codec = 'AAC'
        scene.render.ffmpeg.constant_rate_factor = 'HIGH'
    else:
        ims.file_format = 'PNG'
        ims.color_mode = 'RGBA' if props.render_transparent else 'RGB'
        scene.render.film_transparent = props.render_transparent
