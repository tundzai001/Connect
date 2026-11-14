import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class BlenderMaterialTests(unittest.TestCase):
    def test_transparency_uses_available_blender_api(self):
        path = Path(__file__).resolve().parents[1] / 'aitogy.click/scripts/generate_blender_connect.py'
        spec = importlib.util.spec_from_file_location('connect_blender_generator', path)
        module = importlib.util.module_from_spec(spec)
        with patch.dict('sys.modules', {'bmesh': Mock(), 'bpy': Mock(), 'mathutils': SimpleNamespace(Euler=Mock(), Matrix=Mock(), Vector=Mock())}):
            spec.loader.exec_module(module)
        modern = SimpleNamespace(surface_render_method='DITHERED')
        legacy = SimpleNamespace(blend_method='OPAQUE')
        module.set_material_transparency(modern, 0.5)
        module.set_material_transparency(legacy, 0.5)
        self.assertEqual(modern.surface_render_method, 'BLENDED')
        self.assertEqual(legacy.blend_method, 'BLEND')
        opaque = SimpleNamespace(surface_render_method='DITHERED')
        module.set_material_transparency(opaque, float('nan'))
        module.set_material_transparency(opaque, 1.0)
        self.assertEqual(opaque.surface_render_method, 'DITHERED')
