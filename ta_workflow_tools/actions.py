"""Action library and non-destructive editing for imported skeletal clips."""
import math
import bpy
from mathutils import Quaternion
from bpy.props import StringProperty
from .utils import get_armature, get_physics_bone_names
from .animation_repair import transform_bone_name


def curves(action):
    if getattr(action, 'layers', None):
        if len(action.slots) != 1 or len(action.layers) != 1:
            return None
        strips = action.layers[0].strips
        if len(strips) != 1 or len(strips[0].channelbags) != 1:
            return None
        return strips[0].channelbags[0].fcurves
    return getattr(action, 'fcurves', None)


def kind(a):
    if 'ta_merge_sources' in a:
        return 'MERGED'
    return 'RIB' if a.name.casefold().startswith('rib_') else 'BODY'


def library(arm):
    names = set(arm.pose.bones.keys())
    for a in bpy.data.actions:
        col = curves(a)
        if col and any(transform_bone_name(fc) in names for fc in col):
            yield a


def filtered(items, props):
    return [a for a in items if props.action_query.casefold() in a.name.casefold()
            and props.action_kind in ('ALL', kind(a))]


def bounds(col):
    spans = [fc.range() for fc in col if len(fc.keyframe_points)]
    if not spans:
        raise ValueError('没有可编辑的关键帧')
    return math.floor(min(x for x, y in spans)), math.ceil(max(y for x, y in spans))


def write(fc, points):
    keys = fc.keyframe_points
    keys.clear()
    keys.add(len(points))
    keys.foreach_set('co', [v for pair in points for v in pair])
    for key in keys:
        key.interpolation = 'LINEAR'
    fc.update()


def simplify(points, tolerance):
    keep = {0, len(points)-1}
    stack = [(0, len(points)-1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        x, y = points[i]
        slope = (points[j][1]-y)/(points[j][0]-x)
        err, k = max((abs(points[t][1]-y-slope*(points[t][0]-x)), t)
                     for t in range(i+1, j))
        if err > tolerance:
            keep.add(k)
            stack.extend(((i, k), (k, j)))
    return [points[i] for i in sorted(keep)]


def edit(col, mode, p):
    start, end = bounds(col)
    if mode == 'TRIM':
        if not start <= p.clip_start < p.clip_end <= end:
            raise ValueError(f'裁剪范围应在 {start} 到 {end} 内，起帧须小于止帧')
        start, end = p.clip_start, p.clip_end
    if mode != 'REDUCE' and not 0 < end-start < 3000:
        raise ValueError('需要 2 至 3000 帧')
    if any(fc.modifiers or len(fc.sampled_points) for fc in col):
        raise ValueError('请先烘焙带修改器或采样点的曲线')
    removed = 0
    groups = {}
    for fc in col:
        if not len(fc.keyframe_points):
            continue
        if mode == 'REDUCE':
            if any(k.interpolation != 'LINEAR' for k in fc.keyframe_points):
                continue
            pts = [tuple(k.co) for k in fc.keyframe_points]
            reduced = simplify(pts, p.tolerance)
            if len(reduced) < len(pts):
                removed += len(pts)-len(reduced)
                write(fc, reduced)
            continue
        if mode == 'LOOP':
            if not transform_bone_name(fc):
                continue
            groups.setdefault(fc.data_path, {})[fc.array_index] = fc
            continue
        write(fc, [(t, fc.evaluate(start+end-t if mode == 'REVERSE' else t))
                   for t in range(start, end+1)])
    if mode == 'REDUCE' and not removed:
        raise ValueError('没有可精简的线性关键帧')
    if mode == 'LOOP' and not groups:
        raise ValueError('没有骨骼变换曲线')
    for path, channels in groups.items():
        blend = min(p.loop_frames, end-start)
        first = end-blend
        quat = path.endswith('.rotation_quaternion')
        if quat and set(channels) != set(range(4)):
            raise ValueError('四元数通道不完整')
        series = {i: [] for i in channels}
        for t in range(first, end+1):
            u = (t-first)/blend
            w = u*u*(3-2*u)
            if quat:
                q = Quaternion([channels[i].evaluate(t) for i in range(4)])
                target = Quaternion([channels[i].evaluate(start) for i in range(4)])
                values = q.normalized().slerp(target.normalized(), w)
            else:
                values = {i: fc.evaluate(t)*(1-w)+fc.evaluate(start)*w
                          for i, fc in channels.items()}
            for i in channels:
                series[i].append((t, values[i]))
        for i, fc in channels.items():
            for k in list(fc.keyframe_points)[::-1]:
                if k.co.x >= first:
                    fc.keyframe_points.remove(k, fast=True)
            for t, value in series[i]:
                fc.keyframe_points.insert(t, value, options={'FAST'}).interpolation = 'LINEAR'
            fc.update()
    return removed


def merge_pair(arm, base, rib, physical):
    body, extra = curves(base), curves(rib)
    start, end = bounds(body)
    if bounds(extra) != (start, end) or end-start >= 3000:
        raise ValueError('帧范围不同或超过 3000 帧')
    names = set(arm.pose.bones.keys())
    allowed = names | {None}
    for col in (body, extra):
        if any(transform_bone_name(fc) not in allowed for fc in col):
            raise ValueError('骨架不匹配')
    parts = [fc for fc in extra if transform_bone_name(fc) in physical and not fc.mute
             and len(fc.keyframe_points)]
    if not parts or not any(transform_bone_name(fc) in names-physical for fc in body):
        raise ValueError('缺少角色或物理通道')
    result = base.copy()
    try:
        result.name = base.name + '_Merged'
        dst = curves(result)
        for fc in list(dst):
            if transform_bone_name(fc) in physical:
                dst.remove(fc)
        for source in parts:
            fc = dst.new(source.data_path, index=source.array_index)
            write(fc, [(t, source.evaluate(t)) for t in range(start, end+1)])
        result['ta_merge_sources'] = str([base.name, rib.name])
        result.use_fake_user = True
        return result
    except Exception:
        bpy.data.actions.remove(result)
        raise


def activate(context, arm, action):
    start, end = bounds(curves(action))
    ad = arm.animation_data_create()
    if ad.action and not ad.action.library:
        ad.action.use_fake_user = True
    if ad.action:
        old = curves(ad.action)
        if old:
            paths = {fc.data_path for fc in curves(action)}
            for fc in old:
                name = transform_bone_name(fc)
                if name and name in arm.pose.bones and fc.data_path not in paths:
                    pb = arm.pose.bones[name]
                    prop = fc.data_path.rsplit('.', 1)[-1]
                    defaults = {'rotation_quaternion': (1, 0, 0, 0),
                                'rotation_axis_angle': (0, 1, 0, 0), 'scale': (1, 1, 1)}
                    setattr(pb, prop, defaults.get(prop, (0, 0, 0)))
    ad.action = action
    if getattr(action, 'slots', None):
        ad.action_slot = action.slots[0]
    scene = context.scene
    scene.frame_start, scene.frame_end = start, end
    scene.frame_set(start)


class TA_OT_actions(bpy.types.Operator):
    bl_idname = 'dancetool.actions'
    bl_label = '动作管理与编辑'
    bl_options = {'UNDO'}
    mode: StringProperty(options={'HIDDEN'})
    target: StringProperty(options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        arm = get_armature(context)
        return arm and arm.mode != 'EDIT' and not (arm.animation_data and arm.animation_data.use_tweak_mode)

    def execute(self, context):
        arm = get_armature(context)
        p = context.scene.dancetool
        current = arm.animation_data.action if arm.animation_data else None
        items = list(library(arm))
        visible = filtered(items, p)
        mode = self.mode
        try:
            if mode in {'NEXT', 'PREV', 'SET'}:
                if not visible:
                    raise ValueError('没有匹配动作')
                if mode == 'SET':
                    action = bpy.data.actions.get(self.target)
                    if action not in visible:
                        raise ValueError('动作已失效')
                else:
                    delta = 1 if mode == 'NEXT' else -1
                    pos = visible.index(current) if current in visible else (-1 if delta == 1 else 0)
                    action = visible[(pos+delta) % len(visible)]
                activate(context, arm, action)
                return {'FINISHED'}
            if mode in {'MATCH', 'BATCH'}:
                physical = set(get_physics_bone_names(context, arm))
                if not physical:
                    raise ValueError('请先确认物理骨骼识别范围')
                done, skipped = [], []
                for base in visible:
                    if kind(base) != 'BODY' or 'ta_edit' in base:
                        continue
                    matches = [a for a in items if a.name.casefold() == 'rib_'+base.name.casefold()]
                    if len(matches) != 1:
                        skipped.append(base.name+' 未唯一配对')
                        continue
                    if mode == 'MATCH':
                        done.append(base.name+' + '+matches[0].name)
                        continue
                    try:
                        result = merge_pair(arm, base, matches[0], physical)
                        done.append(result.name)
                    except Exception as exc:
                        skipped.append(f'{base.name} {exc}')
                message = f'{"配对" if mode == "MATCH" else "合并"} {len(done)} 组，跳过 {len(skipped)} 组'
                print(message, *done, *skipped, sep=chr(10))
                self.report({'INFO'} if done else {'WARNING'}, message+' '+ ' / '.join((done+skipped)[:3]))
                return {'FINISHED'} if done else {'CANCELLED'}
            labels = {'TRIM':'裁剪','REVERSE':'倒放','LOOP':'循环','REDUCE':'精简'}
            if current not in items or mode not in labels:
                raise ValueError('请选择单槽位骨骼动作')
            result = current.copy()
            try:
                result.name = current.name+'_'+labels[mode]
                removed = edit(curves(result), mode, p)
                result.use_frame_range = False
                result['ta_edit'] = mode
                result.use_fake_user = True
                activate(context, arm, result)
            except Exception:
                bpy.data.actions.remove(result)
                raise
            self.report({'INFO'}, result.name + (f' 减少 {removed} 个关键帧' if removed else ''))
            return {'FINISHED'}
        except Exception as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


def draw_actions(layout, context, header):
    p = context.scene.dancetool
    arm = get_armature(context)
    current = arm.animation_data.action if arm.animation_data else None
    box = layout.box()
    header(box.row(), p, 'show_manager', '动作管理器')
    if p.show_manager:
        box.prop(p, 'action_query', text='', icon='VIEWZOOM')
        box.prop(p, 'action_kind', expand=True)
        items = list(library(arm))
        visible = filtered(items, p)
        pos = visible.index(current) if current in visible else 0
        start = max(0, min(pos-3, len(visible)-7))
        box.label(text=f'匹配 {len(visible)} 个单槽位动作')
        for a in visible[start:start+7]:
            label = f'{a.name}  {int(a.frame_range[1]-a.frame_range[0])+1}帧' + ('  ✓' if any(b.name.casefold() == 'rib_'+a.name.casefold()
                                          for b in items) else '')
            op = box.operator('dancetool.actions', text=label, depress=a == current)
            op.mode, op.target = 'SET', a.name
        row = box.row(align=True)
        row.operator('dancetool.actions', text='上一个').mode = 'PREV'
        row.operator('screen.animation_play', text='', icon='PAUSE' if context.screen and context.screen.is_animation_playing else 'PLAY')
        row.operator('dancetool.actions', text='下一个').mode = 'NEXT'
        row = box.row(align=True)
        row.operator('dancetool.actions', text='检查配对').mode = 'MATCH'
        row.operator('dancetool.actions', text='批量修复合并').mode = 'BATCH'
    box = layout.box()
    header(box.row(), p, 'show_edit', '动作编辑 · 生成副本')
    if p.show_edit:
        row = box.row(align=True)
        row.prop(p, 'clip_start')
        row.prop(p, 'clip_end')
        row = box.row(align=True)
        row.operator('dancetool.actions', text='裁剪').mode = 'TRIM'
        row.operator('dancetool.actions', text='倒放').mode = 'REVERSE'
        row = box.row()
        row.prop(p, 'loop_frames')
        row.operator('dancetool.actions', text='循环修复').mode = 'LOOP'
        row = box.row()
        row.prop(p, 'tolerance')
        row.operator('dancetool.actions', text='精简线性帧').mode = 'REDUCE'
