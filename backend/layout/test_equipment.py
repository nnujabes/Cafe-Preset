"""Open kitchen geometry, retained equipment and generated object fields."""
import copy
import unittest

from shapely.geometry import Polygon

import counter_place
import equipment as EQ
import synth_to_space
import test_spaces
import zones as Z
import metrics


class EquipmentTests(unittest.TestCase):
    def setUp(self):
        self.space = synth_to_space.convert(test_spaces.spaces()['T2'])
        self.items, self.notes = EQ.place(self.space, {})

    def test_open_kitchen_keeps_sinks_and_refrigeration(self):
        kinds = {e['kind'] for e in self.items}
        self.assertTrue({'hand_sink', 'sink_2', 'fridge_4door', 'drink_fridge'} <= kinds,
                        (kinds, self.notes))

    def test_equipment_and_staff_strip_avoid_fixed_bodies(self):
        fixed = [Z.obj_poly(o) for o in self.space['objects']]
        bodies = [Z.obj_poly(e) for e in self.items if e['region'] not in ('under_counter', 'on_counter') and e['kind'] != 'wall_shelf']
        for i, body in enumerate(bodies):
            self.assertTrue(Z.room_poly(self.space).buffer(.001).covers(body))
            for other in fixed + bodies[:i]:
                self.assertLessEqual(body.intersection(other).area, .011)
        for e in self.items:
            if e.get('aisle'):
                aisle = Polygon(e['aisle'])
                for f in fixed:
                    self.assertLessEqual(aisle.intersection(f).area, .011)

    def test_windows_are_not_ignored_when_building_forbidden_regions(self):
        walls = {w['id']: w for w in self.space['walls']}
        bands = [Z.wall_band(walls[o['wall']], .3, o['offset'] - o['w']/2,
                             o['offset'] + o['w']/2) for o in self.space['openings']
                 if o['type'] in ('window', 'glass_front')]
        for e in self.items:
            if e['region'] == 'open_kitchen':
                for band in bands:
                    self.assertLessEqual(Z.obj_poly(e).intersection(band).area, .011)

    def test_cached_results_are_independent(self):
        self.items[0]['center'][0] = -999
        again, _ = EQ.place(self.space, {})
        self.assertNotEqual(again[0]['center'][0], -999)

    def test_open_equipment_does_not_cut_staff_access(self):
        for name in ('T2', 'T3', 'T4', 'T5'):
            space = synth_to_space.convert(test_spaces.spaces()[name])
            self.assertTrue(metrics.staff_access(space, {'furniture': space['objects']}), name)

    def test_proposed_counter_and_showcase_have_required_fields(self):
        space = copy.deepcopy(self.space)
        space['objects'] = []
        result, _ = counter_place.ensure(space)
        self.assertTrue(result['objects'])
        for obj in result['objects']:
            self.assertIn('color', obj)
            self.assertEqual(obj['conf'], 1.0)

    def test_independent_audit_catches_furniture_in_staff_frontage(self):
        import audit
        e = next(e for e in self.items if e.get('aisle'))
        p = Polygon(e['aisle']).centroid
        cand = {'candidate_id': 'a', 'store_id': self.space['meta']['store_id'],
                'base_version': self.space['meta']['version'], 'style': 'white_minimal',
                'furniture': [{'id': 'plant_999', 'type': 'plant', 'model': None,
                               'center': [p.x, p.y, .4], 'size': [.3, .3, .8],
                               'rot_z': 0, 'seats': 0, 'color': None}],
                'seats': [], 'speakers': [], 'changed_objects': [], 'removed_objects': [],
                'metrics': {'seats': 0, 'min_aisle_m': None}}
        problems, _ = audit.audit_cand(test_spaces.spaces()['T2'], self.space, cand, 0, True)
        self.assertTrue(any(name == '주방 장비 앞' for name, _ in problems))


if __name__ == '__main__':
    unittest.main()
