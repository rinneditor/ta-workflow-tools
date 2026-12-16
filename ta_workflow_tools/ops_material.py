# -*- coding: utf-8 -*-
"""材质/渲染操作符：收集贴图到文件夹、一键渲染。"""

import os
import re
from pathlib import Path

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator

from .utils import (
    apply_render_settings,
    collect_meshes,
    export_image,
    gather_images,
    get_current_model,
)


def _texture_index(root):
    """Index exported texture files by lowercase stem."""
    index = {}
    for path in sorted(Path(root).rglob('*'), key=lambda p: str(p).casefold()):
        if path.is_file() and path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.tga', '.bmp', '.tif', '.tiff', '.exr', '.hdr', '.webp'}:
            index.setdefault(path.stem.casefold(), []).append(path)
    return index


def _find_texture(index, material_name, suffix):
    key = re.sub(r'\.\d{3,}$', '', material_name.casefold())
    if key.startswith('mi_'):
        key = key[3:]
    if not key:
        return None
    candidates = []
    for stem, paths in index.items():
        if not stem.endswith('_' + suffix):
            continue
        body = stem[:-(len(suffix) + 1)]
        if body != key and not body.endswith('_' + key):
            continue
        rank = 0 if body in {key, 't_' + key} else 1
        candidates.extend((rank, path) for path in paths)
    if not candidates:
        return None
    best = min(rank for rank, _ in candidates)
    matches = [path for rank, path in candidates if rank == best]
    if len(matches) != 1:
        raise ValueError(f'{material_name} 的 {suffix.upper()} 贴图不唯一: '
                         + ', '.join(str(path) for path in matches))
    return matches[0]


def _load_texture(path, non_color=False):
    image = bpy.data.images.load(str(path), check_existing=True)
    if non_color and image.colorspace_settings.name != 'Non-Color':
        # Never change the color space of an image already used by another material.
        image = image.copy()
        image.colorspace_settings.name = 'Non-Color'
    return image


def _build_material(material, index):
    """Build a replacement; the caller commits slots only after all builds succeed."""
    if material is None:
        return None, 0
    source_name = material.get('ta_material_source', material.name)
    base = _find_texture(index, source_name, 'd')
    normal = _find_texture(index, source_name, 'n')
    if base is None and normal is None:
        return None, 0
    replacement = material.copy()
    replacement.name = source_name + '_TA'
    replacement['ta_material_source'] = source_name
    try:
        count = _populate_material(replacement, base, normal)
    except Exception:
        bpy.data.materials.remove(replacement)
        raise
    return replacement, count


def _populate_material(material, base, normal):
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    shader = tree.nodes.new('ShaderNodeBsdfPrincipled')
    output.location = (520, 0)
    shader.location = (220, 0)
    tree.links.new(shader.outputs['BSDF'], output.inputs['Surface'])
    count = 0
    if base:
        node = tree.nodes.new('ShaderNodeTexImage')
        node.name = 'TA_BaseColor'
        node.label = 'Base Color'
        node.image = _load_texture(base)
        node.location = (-420, 80)
        tree.links.new(node.outputs['Color'], shader.inputs['Base Color'])
        count += 1
        if 'alpha' in material.name.casefold() and 'Alpha' in node.outputs and 'Alpha' in shader.inputs:
            tree.links.new(node.outputs['Alpha'], shader.inputs['Alpha'])
            try:
                material.surface_render_method = 'DITHERED'
            except Exception:
                pass
    if normal:
        node = tree.nodes.new('ShaderNodeTexImage')
        node.name = 'TA_NormalTexture'
        node.label = 'Normal'
        node.image = _load_texture(normal, non_color=True)
        node.location = (-420, -120)
        normal_map = tree.nodes.new('ShaderNodeNormalMap')
        normal_map.location = (-120, -120)
        tree.links.new(node.outputs['Color'], normal_map.inputs['Color'])
        tree.links.new(normal_map.outputs['Normal'], shader.inputs['Normal'])
        count += 1
    return count


def apply_materials(meshes, index):
    """Atomically replace object slots, including objects sharing mesh datablocks."""
    slots = [(mesh, i, slot.link, slot.material)
             for mesh in meshes for i, slot in enumerate(mesh.material_slots)
             if slot.material]
    originals = {material for _, _, _, material in slots}
    images_before = {image.as_pointer() for image in bpy.data.images}
    replacements, committed = {}, []
    textures = 0
    try:
        for material in sorted(originals, key=lambda m: m.name):
            replacement, count = _build_material(material, index)
            if replacement is not None:
                replacements[material] = replacement
                textures += count
        for mesh, i, link, material in slots:
            if material not in replacements:
                continue
            committed.append((mesh, i, link, material))
            slot = mesh.material_slots[i]
            slot.link = 'OBJECT'
            slot.material = replacements[material]
    except Exception:
        for mesh, i, link, material in reversed(committed):
            slot = mesh.material_slots[i]
            slot.material = material
            slot.link = link
        for replacement in replacements.values():
            bpy.data.materials.remove(replacement)
        for image in list(bpy.data.images):
            if image.as_pointer() not in images_before and image.users == 0:
                bpy.data.images.remove(image)
        raise
    for material in replacements:
        material.use_fake_user = True
    return len(replacements), textures


class DANCETOOL_OT_apply_materials(Operator):
    bl_idname = 'dancetool.apply_materials'
    bl_label = '一键上材质'
    bl_description = '按材质槽名称匹配导出贴图，创建基础色和法线节点'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return get_current_model(context) is not None

    def execute(self, context):
        props = context.scene.dancetool
        root = bpy.path.abspath(props.tex_source_dir) if props.tex_source_dir.strip() else ''
        if not root or not os.path.isdir(root):
            self.report({'ERROR'}, '请先设置“贴图所在目录”')
            return {'CANCELLED'}
        index = _texture_index(root)
        if not index:
            self.report({'ERROR'}, f'目录中没有找到支持的贴图: {root}')
            return {'CANCELLED'}
        try:
            changed, textures = apply_materials(collect_meshes(context), index)
        except Exception as ex:
            self.report({'ERROR'}, f'上材质失败，原材质已保留: {ex}')
            return {'CANCELLED'}
        if not changed:
            self.report({'WARNING'}, '没有按材质名称匹配到 *_D 或 *_N 贴图')
            return {'CANCELLED'}
        self.report({'INFO'}, f'已创建 {changed} 个材质副本，连接 {textures} 张贴图，原材质已保留')
        return {'FINISHED'}


class DANCETOOL_OT_collect_textures(Operator):
    bl_idname = "dancetool.collect_textures"
    bl_label = "收集贴图到文件夹"
    bl_description = "收集当前角色用到的所有贴图，复制/导出到指定文件夹（可选更新路径）"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return get_current_model(context) is not None

    def execute(self, context):
        props = context.scene.dancetool
        blend_dir = os.path.dirname(bpy.data.filepath)
        if props.tex_export_dir.strip():
            target = bpy.path.abspath(props.tex_export_dir)
        elif blend_dir:
            target = os.path.join(blend_dir, "textures")
        else:
            self.report({'ERROR'}, "请先保存 .blend 文件，或指定“自定义导出目录”")
            return {'CANCELLED'}
        target = os.path.abspath(target)
        try:
            os.makedirs(target, exist_ok=True)
        except Exception as ex:
            self.report({'ERROR'}, f"无法创建目录: {ex}")
            return {'CANCELLED'}

        meshes = collect_meshes(context)
        images = gather_images(meshes)
        if not images:
            self.report({'WARNING'}, "没有在材质里找到任何贴图")
            return {'CANCELLED'}

        done, failed = 0, []
        for img in images:
            try:
                out = export_image(img, target)
            except Exception as ex:
                failed.append(f'{img.name}: {ex}')
                continue
            done += 1
            if props.tex_update_paths:
                try:
                    img.filepath = bpy.path.relpath(out)
                except RuntimeError:
                    img.filepath = out
                img.filepath_raw = img.filepath

        msg = f"已导出 {done} 张贴图到: {target}"
        if failed:
            msg += f"（失败 {len(failed)} 张: {', '.join(failed[:3])} 等）"
        self.report({'WARNING'} if failed else {'INFO'}, msg)
        return {'FINISHED'} if done else {'CANCELLED'}


class DANCETOOL_OT_render(Operator):
    bl_idname = "dancetool.render"
    bl_label = "一键渲染"
    bl_description = "按下方渲染设置先配置场景，再开始渲染（动画或当前帧）"
    bl_options = {'REGISTER'}

    render_still: BoolProperty(name="渲染当前帧", default=False)

    def execute(self, context):
        scn = context.scene
        if not scn.camera and not any(m.camera for m in scn.timeline_markers):
            self.report({'WARNING'}, '请先设置场景摄像机')
            return {'CANCELLED'}
        try:
            apply_render_settings(scn, scn.dancetool, still=self.render_still)
        except Exception as ex:
            self.report({'ERROR'}, f'渲染设置失败: {ex}')
            return {'CANCELLED'}
        try:
            mode = 'EXEC_DEFAULT' if bpy.app.background else 'INVOKE_DEFAULT'
            if self.render_still:
                result = bpy.ops.render.render(mode, write_still=True)
            else:
                result = bpy.ops.render.render(mode, animation=True)
        except RuntimeError as ex:
            self.report({'ERROR'}, f'渲染失败: {ex}')
            return {'CANCELLED'}
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}
