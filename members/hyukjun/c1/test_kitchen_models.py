import json
import pathlib
import struct
import unittest

import audit as A
import equipment
import synth_to_space
import test_spaces

ROOT = pathlib.Path('D:/cafe-preset/assets/models/kitchen_1211')


class KitchenModelTests(unittest.TestCase):
    def test_seventeen_exported_models_and_four_views(self):
        manifest = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(len(manifest), 17)
        for name, meta in manifest.items():
            with self.subTest(name=name):
                raw = (ROOT / (name + '.glb')).read_bytes()
                self.assertEqual(struct.unpack_from('<III', raw), (0x46546c67, 2, len(raw)))
                length, _ = struct.unpack_from('<II', raw, 12)
                model = json.loads(raw[20:20 + length])
                self.assertTrue(model['meshes'])
                self.assertEqual(len(meta['views']), 4)
                for view in meta['views']:
                    self.assertTrue((ROOT / view).is_file(), view)
                if name.startswith('table_2_glass'):
                    self.assertTrue(any(m.get('extensions', {}).get('KHR_materials_transmission', {}).get('transmissionFactor', 0) > .9 for m in model['materials']))

    def test_actual_equipment_assets_reach_scene(self):
        spec = test_spaces.spaces()['T2']
        space = synth_to_space.convert(spec)
        cand = {'candidate_id': 'a', 'style': 'white_minimal', 'furniture': [],
                'seats': [], 'speakers': [], 'metrics': {'seats': 0, 'min_aisle_m': None}}
        scene, _ = A.C1V.view_of(spec, 'asset_test', space, cand, [])
        items = scene['equipment']
        self.assertTrue({'hand_sink', 'sink_2', 'fridge_4door', 'drink_fridge'} <= {e['kind'] for e in items})
        for e in items:
            path = pathlib.Path('D:/cafe-preset/assets/models') / (e['asset_model'] + '.glb')
            self.assertTrue(path.is_file(), str(path))
        self.assertEqual(next(e for e in items if e['kind'] == 'drink_fridge')['asset_model'], 'v3/drink_fridge')


if __name__ == '__main__':
    unittest.main()
