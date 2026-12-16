# -*- coding: utf-8 -*-
"""Small rigid-body chains, baked into a new action without touching other caches."""
import bpy
from mathutils import Matrix

from .utils import (
    get_action_frame_range,
    get_physics_bone_names,
    bone_selected,
    set_bone_selected,
)


def run_physics(operator, context):
    arm = context.active_object
    scene = context.scene
    props = scene.dancetool
    start, end = get_action_frame_range(context, arm)
    if end - start > 3000:
        operator.report({'ERROR'}, '动作超过 3000 帧，请先裁剪动作')
        return {'CANCELLED'}
    # Do not bake/free/alter another setup's world or point caches.
    if scene.rigidbody_world is not None:
        operator.report({'ERROR'}, '场景已有刚体世界；请在独立场景运行此功能，避免影响现有模拟')
        return {'CANCELLED'}
    names = [p.name for p in arm.pose.bones if bone_selected(p)]
    if not names:
        names = get_physics_bone_names(context, arm)
    if not names or len(names) > 48:
        operator.report({'WARNING'}, '请选中 2～48 根具有父子关系的骨骼')
        return {'CANCELLED'}
    name_set = set(names)
    parents = {}
    for name in names:
        p = arm.pose.bones[name].parent
        # Require contiguous chains: bridging skipped bones changes the rig.
        if p and p.name not in name_set and any(a.name in name_set for a in p.parent_recursive):
            operator.report({'ERROR'}, '请连续选择骨骼链，不要跳过中间骨骼')
            return {'CANCELLED'}
        parents[name] = p.name if p and p.name in name_set else None
    if not any(parents.values()):
        operator.report({'WARNING'}, '至少需要一条具有父子关系的骨骼链')
        return {'CANCELLED'}
    roots = [n for n in names if parents[n] is None]
    old_frame, old_mode = scene.frame_current, arm.mode
    old_subframe = scene.frame_subframe
    old_selected = list(context.selected_objects)
    old_bones = [p.name for p in arm.pose.bones if bone_selected(p)]
    old_active_bone = arm.data.bones.active
    original_action = arm.animation_data.action
    original_slot = getattr(arm.animation_data, 'action_slot', None)
    original_fake = original_action.use_fake_user
    objects, meshes, helper_actions, constraints, world_collections = [], [], [], [], []
    new_action = None
    succeeded = False

    def activate(obj):
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        context.view_layer.objects.active = obj

    def dispose():
        for pb, con in constraints:
            pb.constraints.remove(con)
        # Bullet constraints must be freed while BOTH referenced bodies exist.
        for obj in objects:
            if obj.rigid_body_constraint:
                activate(obj)
                bpy.ops.rigidbody.constraint_remove()
        context.view_layer.update()
        for obj in reversed(objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        if scene.rigidbody_world:
            bpy.ops.rigidbody.world_remove()
        for mesh in meshes:
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        for action in helper_actions:
            if action.users == 0:
                bpy.data.actions.remove(action)
        for collection in world_collections:
            if collection.users == 0 or len(collection.objects) == 0:
                bpy.data.collections.remove(collection)

    try:
        if arm.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        # Sample original root motion BEFORE adding any driving constraints.
        samples = {n: [] for n in roots}
        for frame in range(start, end + 1):
            scene.frame_set(frame)
            evaluated = arm.evaluated_get(context.evaluated_depsgraph_get())
            for n in roots:
                samples[n].append((evaluated.matrix_world @ evaluated.pose.bones[n].matrix).copy())
        scene.frame_set(start)
        evaluated = arm.evaluated_get(context.evaluated_depsgraph_get())
        transforms = {n: (evaluated.matrix_world @ evaluated.pose.bones[n].matrix).copy() for n in names}
        lengths = {n: (evaluated.matrix_world.to_3x3() @ evaluated.pose.bones[n].vector).length for n in names}
        if any(abs(s - 1.0) > 1e-4 for m in transforms.values() for s in m.to_scale()):
            raise ValueError('骨架或骨骼含缩放，请先在副本中应用缩放后再模拟')
        bpy.ops.rigidbody.world_add()
        world = scene.rigidbody_world
        world.point_cache.frame_start, world.point_cache.frame_end = start, end
        world.substeps_per_frame = 10
        world.solver_iterations = 20
        bodies, targets = {}, {}
        for n in names:
            length = max(lengths[n], 0.001)
            radius = max(length * 0.08, 0.001)
            mesh = bpy.data.meshes.new('DFT_body_' + n)
            meshes.append(mesh)
            verts = [(x * radius, (y - 0.5) * length, z * radius)
                     for x, y, z in [(-1,0,-1),(1,0,-1),(1,1,-1),(-1,1,-1),
                                     (-1,0,1),(1,0,1),(1,1,1),(-1,1,1)]]
            mesh.from_pydata(verts, [], [(0,3,2,1),(4,5,6,7),(0,1,5,4),
                                        (1,2,6,5),(2,3,7,6),(3,0,4,7)])
            mesh.update()
            obj = bpy.data.objects.new('DFT_phys_' + n, mesh)
            objects.append(obj)
            scene.collection.objects.link(obj)
            offset = Matrix.Translation((0, length * 0.5, 0))
            obj.matrix_world = transforms[n] @ offset
            obj.hide_render = True
            obj.display_type = 'WIRE'
            activate(obj)
            bpy.ops.rigidbody.object_add()
            rb = obj.rigid_body
            rb.mass = 0.05
            rb.collision_shape = 'BOX'
            rb.use_margin = True
            rb.collision_margin = 0.001
            rb.use_deactivation = False
            rb.collision_collections = (False,) * 20
            bodies[n] = obj
            target = bpy.data.objects.new('DFT_target_' + n, None)
            objects.append(target)
            scene.collection.objects.link(target)
            target.parent = obj
            target.matrix_basis = offset.inverted()
            target.empty_display_size = radius
            targets[n] = target
            if n in roots:
                rb.kinematic = True
                obj.rotation_mode = 'QUATERNION'
                previous = None
                for frame, matrix in zip(range(start, end + 1), samples[n]):
                    loc, rot, _ = (matrix @ offset).decompose()
                    if previous is not None and previous.dot(rot) < 0:
                        rot.negate()
                    previous = rot.copy()
                    obj.location, obj.rotation_quaternion = loc, rot
                    obj.keyframe_insert('location', frame=frame)
                    obj.keyframe_insert('rotation_quaternion', frame=frame)
                helper_actions.append(obj.animation_data.action)
        for n in names:
            parent = parents[n]
            if parent is None:
                continue
            joint = bpy.data.objects.new('DFT_joint_' + n, None)
            objects.append(joint)
            scene.collection.objects.link(joint)
            joint.matrix_world = transforms[n]
            joint.empty_display_size = 0.02
            activate(joint)
            bpy.ops.rigidbody.constraint_add(type='GENERIC_SPRING')
            con = joint.rigid_body_constraint
            con.object1, con.object2 = bodies[parent], bodies[n]
            con.disable_collisions = True
            for axis in 'xyz':
                setattr(con, 'use_limit_lin_' + axis, True)
                setattr(con, 'limit_lin_' + axis + '_lower', 0.0)
                setattr(con, 'limit_lin_' + axis + '_upper', 0.0)
                setattr(con, 'use_spring_ang_' + axis, True)
                setattr(con, 'spring_stiffness_ang_' + axis, props.phys_stiffness)
                setattr(con, 'spring_damping_ang_' + axis, props.phys_damping)
        world_collections = [c for c in (world.collection, world.constraints) if c]
        for n in names:
            pb = arm.pose.bones[n]
            con = pb.constraints.new('COPY_TRANSFORMS')
            constraints.append((pb, con))
            con.name = 'DFT_spring_' + n
            con.target = targets[n]
            con.target_space = con.owner_space = 'WORLD'
        scene.frame_set(start)
        activate(arm)
        bpy.ops.object.mode_set(mode='POSE')
        bpy.ops.pose.select_all(action='DESELECT')
        for n in names:
            set_bone_selected(arm.pose.bones[n], True)
        arm.data.bones.active = arm.data.bones[names[0]]
        # Preserve unselected curves; modify only a new copy, never the original.
        new_action = original_action.copy()
        new_action.name = original_action.name + '_Physics'
        arm.animation_data.action = new_action
        if original_slot:
            arm.animation_data.action_slot = next(s for s in new_action.slots if s.handle == original_slot.handle)
        result = bpy.ops.nla.bake(frame_start=start, frame_end=end, step=1,
                                  only_selected=True, visual_keying=True,
                                  clear_constraints=False, use_current_action=True,
                                  bake_types={'POSE'})
        if 'FINISHED' not in result:
            raise RuntimeError('骨骼烘焙未完成')
        original_action.use_fake_user = True
        succeeded = True
    except Exception as exc:
        arm.animation_data.action = original_action
        if original_slot:
            arm.animation_data.action_slot = original_slot
        original_action.use_fake_user = original_fake
        if new_action and new_action.users == 0:
            bpy.data.actions.remove(new_action)
        operator.report({'ERROR'}, f'添加物理失败（原动作已恢复）: {exc}')
    finally:
        if arm.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        if not succeeded or not operator.keep_helpers:
            # Collect world collections even if creation failed partway through.
            if scene.rigidbody_world:
                world_collections = [c for c in (scene.rigidbody_world.collection,
                                                 scene.rigidbody_world.constraints) if c]
            dispose()
        bpy.ops.object.select_all(action='DESELECT')
        for obj in old_selected:
            obj.select_set(True)
        context.view_layer.objects.active = arm
        for pb in arm.pose.bones:
            set_bone_selected(pb, pb.name in old_bones)
        arm.data.bones.active = old_active_bone
        if old_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode=old_mode)
        scene.frame_set(old_frame, subframe=old_subframe)
    if not succeeded:
        return {'CANCELLED'}
    suffix = '；保留了网格刚体与约束，根部跟随烘焙时的原动作' if operator.keep_helpers else ''
    operator.report({'INFO'}, f'已烘焙 {len(names)} 根骨骼到新动作（{start}–{end} 帧）{suffix}')
    return {'FINISHED'}
