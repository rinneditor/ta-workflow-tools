"""Run with Blender --background --factory-startup --python-exit-code 1."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ta_workflow_tools.ops_material import _texture_index, _find_texture, apply_materials


def make_object(name, material):
    mesh = bpy.data.meshes.new(name)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def nodes(material):
    return [(n.name, n.bl_idname) for n in material.node_tree.nodes]


with tempfile.TemporaryDirectory(prefix='ta_material_test_') as folder:
    root = Path(folder)
    for filename in ('T_Body_D.png', 'T_Body_N.png', 'T_Anybody_D.png'):
        image = bpy.data.images.new(filename, width=2, height=2)
        image.filepath_raw = str(root / filename)
        image.file_format = 'PNG'
        image.save()
        bpy.data.images.remove(image)
    index = _texture_index(root)
    assert _find_texture(index, 'MI_Body.001', 'd').name == 'T_Body_D.png'
    assert _find_texture({'t_anybody_d': [root / 'T_Anybody_D.png']}, 'MI_Body', 'd') is None
    other = root / 'duplicate'
    other.mkdir()
    (other / 'T_Body_D.png').write_bytes((root / 'T_Body_D.png').read_bytes())
    try:
        _find_texture(_texture_index(root), 'MI_Body', 'd')
        raise AssertionError('Ambiguous textures must be rejected')
    except ValueError:
        pass

    material = bpy.data.materials.new('MI_Body.001')
    material.use_nodes = True
    material.node_tree.nodes.new('ShaderNodeValue').name = 'OriginalNode'
    original_nodes = nodes(material)
    obj = make_object('Target', material)
    outside = bpy.data.objects.new('OutsideSharedMesh', obj.data)
    bpy.context.collection.objects.link(outside)
    outside_material = make_object('OutsideSharedMaterial', material)
    normal = bpy.data.images.load(str(root / 'T_Body_N.png'), check_existing=True)
    color_space = normal.colorspace_settings.name
    assert apply_materials([obj], index) == (1, 2)
    replacement = obj.material_slots[0].material
    assert replacement != material and obj.material_slots[0].link == 'OBJECT'
    assert outside.material_slots[0].material == material
    assert outside_material.material_slots[0].material == material
    assert nodes(material) == original_nodes and material.use_fake_user
    assert normal.colorspace_settings.name == color_space
    assert replacement.node_tree.nodes['TA_NormalTexture'].image.colorspace_settings.name == 'Non-Color'
    assert apply_materials([obj], index) == (1, 2), 'Repeated application must still match'

    # Fail on a second material after one full replacement has already been built.
    first = bpy.data.materials.new('MI_A')
    first.use_nodes = True
    second = bpy.data.materials.new('MI_B')
    second.use_nodes = True
    a, b = make_object('A', first), make_object('B', second)
    failed_index = {'t_a_d': [root / 'T_Anybody_D.png'],
                    't_b_d': [root / 'does_not_exist.png']}
    before_materials = {m.as_pointer() for m in bpy.data.materials}
    before_images = {i.as_pointer() for i in bpy.data.images}
    try:
        apply_materials([a, b], failed_index)
        raise AssertionError('Expected missing image failure')
    except RuntimeError:
        pass
    assert a.material_slots[0].material == first and a.material_slots[0].link == 'DATA'
    assert b.material_slots[0].material == second and b.material_slots[0].link == 'DATA'
    assert {m.as_pointer() for m in bpy.data.materials} == before_materials
    assert {i.as_pointer() for i in bpy.data.images} == before_images
    # Failure after loading a new image must not leak image or material datablocks.
    before_materials = len(bpy.data.materials)
    before_images = len(bpy.data.images)
    from ta_workflow_tools.ops_material import _populate_material

    def fail_after_population(*args):
        _populate_material(*args)
        raise RuntimeError('Injected after loading image')

    with patch('ta_workflow_tools.ops_material._populate_material', side_effect=fail_after_population):
        try:
            apply_materials([a], failed_index)
            raise AssertionError('Expected injected failure')
        except RuntimeError:
            pass
    assert len(bpy.data.materials) == before_materials and len(bpy.data.images) == before_images

print('PASS: duplicate suffix, boundary matching, ambiguity rejection, shared materials/meshes, '
      'original nodes/color space, repeated application and failure rollback')
