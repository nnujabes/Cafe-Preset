"""20평 넘는 매장의 유리문 냉장고, 카운터 높이에 맞춘 주방 가벽 (12.14 혁준)."""
import copy
import unittest
from functools import lru_cache

from shapely.geometry import LineString

import counter_place as CP
import equipment as EQ
import equipment_check
import kitchen_space as K
import metrics
import zones as Z
from test_real_input import rect


@lru_cache(maxsize=None)
def _base(w, d):
    return K._prepare(CP.ensure(rect(w, d))[0])


def base(w, d):
    return copy.deepcopy(_base(w, d)[0])


def fridge_of(space):
    return next(e for e in EQ.place(space, {})[0] if e['kind'] == 'drink_fridge')


class LargeFridgeTests(unittest.TestCase):
    def test_over_20_pyeong_gets_tall_fridge_in_the_same_kitchen(self):
        for w, d in ((10.6, 7.55), (8., 12.)):
            with self.subTest(size=(w, d)):
                before = base(w, d)
                space, note = K._enlarge(copy.deepcopy(before))
                items, _ = EQ.place(space, {})
                kinds = [e['kind'] for e in items]
                self.assertEqual(kinds.count('drink_fridge'), 1, note)
                self.assertIn('table_fridge', kinds)
                self.assertIn('유리문 냉장고', note)
                self.assertEqual(equipment_check.validate(space, items, {'furniture': space['objects']}), [])
                self.assertTrue(metrics.staff_access(space, {'furniture': space['objects']}))
                # 주방 크기·출입구·카운터는 그대로, 표시만 바뀜
                self.assertEqual(space['kitchen'].pop('profile'), 'coffee_large')
                before['kitchen'].pop('profile')
                self.assertEqual(space, before)

    def test_20_pyeong_or_less_is_unchanged(self):
        before = base(8., 8.)
        space, note = K._enlarge(copy.deepcopy(before))
        self.assertEqual((space, note), (before, ''))
        self.assertNotIn('drink_fridge', {e['kind'] for e in EQ.place(space, {})[0]})

    def test_reason_is_given_when_the_fridge_does_not_fit(self):
        trial = base(10.6, 7.55)
        trial['kitchen']['profile'] = 'coffee_large'
        fridge = fridge_of(trial)
        space = base(10.6, 7.55)
        space['columns'].append({'id': 'column_9', 'center': fridge['center'][:2], 'size': [.3, .3], 'rot_z': 0,
                                 'h': space['room']['ceiling_h']})
        kept, note = K._enlarge(space)
        self.assertEqual(kept['kitchen']['profile'], 'coffee_basic')
        self.assertIn('넣지 못함', note)

    def test_fridge_avoids_a_window_behind_the_row(self):
        space = base(10.6, 7.55)
        space['kitchen']['profile'] = 'coffee_large'
        fridge = fridge_of(space)
        body = Z.obj_poly(fridge)
        wall = min(space['walls'], key=lambda w: LineString([w['p1'], w['p2']]).distance(body.centroid))
        (ux, uy), _, _ = Z.wall_axes(wall)
        offset = (fridge['center'][0]-wall['p1'][0])*ux + (fridge['center'][1]-wall['p1'][1])*uy
        space['openings'].append({'id': 'window_9', 'type': 'window', 'wall': wall['id'], 'offset': offset,
                                  'w': .6, 'h': 1.0, 'sill': 1.0, 'conf': 1.0})
        self.assertGreater(Z.obj_poly(fridge_of(space)).centroid.distance(body.centroid), 2)
        self.assertEqual(equipment_check.validate(space, EQ.place(space, {})[0], {'furniture': space['objects']}), [])

    def test_kitchen_screens_match_counter_height(self):
        for w, d in ((10.6, 7.55), (8., 8.)):
            space = base(w, d)
            counter = next(o for o in space['objects'] if o['type'] == 'counter')
            for screen in space['kitchen']['screens']:
                self.assertAlmostEqual(screen['h'], counter['center'][2] + counter['size'][2]/2)


if __name__ == '__main__':
    unittest.main()
