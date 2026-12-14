import copy
import unittest

import layout
import modify
import safety
from replay_ax_samples import fixture, validate


class FlexResizeTests(unittest.TestCase):
    def setUp(self):
        self.space, self.cand = fixture()
        neighbor = next(f for f in self.cand['furniture'] if f['id'] == 'table_2_1')
        neighbor['center'][:2] = [3.95, 3]
        self.cand['seats'] = []
        for f in self.cand['furniture']:
            if f['type'] not in layout.FIXED:
                for pt in layout.seat_points(f):
                    self.cand['seats'].append({'id': f"s_{len(self.cand['seats']) + 1:02}",
                        'pos': list(pt), 'furniture': f['id'], 'zone': 'inner',
                        'area_type': 'work', 'seat_type': f['type']})

    def test_enlarging_never_touches_the_neighbor(self):
        original = copy.deepcopy(self.cand)
        self.assertEqual(safety.Inspector(self.space, self.cand).measure(self.cand)['penalty'], 0)
        space, cand, result = modify.apply(self.space, self.cand,
            [{'op': 'resize', 'target': 'table_2_0', 'scale': 1.2}])
        self.assertFalse(result['failed'])
        target = next(f for f in cand['furniture'] if f['id'] == 'table_2_0')
        neighbor = next(f for f in cand['furniture'] if f['id'] == 'table_2_1')
        self.assertEqual(target['top_size'], [.84, .84])
        self.assertNotEqual(target['center'], original['furniture'][1]['center'])  # 고른 탁자만 조금 이동
        self.assertEqual(neighbor, next(f for f in original['furniture'] if f['id'] == 'table_2_1'))
        self.assertEqual(cand['metrics']['seats'], self.cand['metrics']['seats'])
        self.assertEqual(safety.Inspector(space, cand).measure(cand)['penalty'], 0)
        self.assertEqual(validate(space, cand, 'flex'), [])
        self.assertTrue(result['notices'])
        self.assertEqual(self.cand, original)

    def test_wall_near_table_moves_a_little_to_enlarge_without_losing_seats(self):
        target = next(f for f in self.cand['furniture'] if f['id'] == 'table_2_0')
        target['center'][0] = .85
        original = copy.deepcopy(self.cand)
        space, cand, result = modify.apply(self.space, self.cand,
            [{'op': 'resize', 'target': 'table_2_0', 'scale': 1.2}])
        self.assertFalse(result['failed'])
        resized=next(f for f in cand['furniture'] if f['id']=='table_2_0')
        self.assertEqual(resized['top_size'],[.84,.84])
        self.assertNotEqual(resized['center'],target['center'])
        self.assertEqual(len(cand['seats']),len(original['seats']))
        self.assertEqual(safety.Inspector(space,cand).measure(cand)['penalty'],0)
        self.assertEqual(validate(space,cand,'wall-near'),[])
        self.assertTrue(any('고른 탁자 세트' in n for n in result['notices']))
        self.assertEqual(self.cand,original)

    def test_unsupported_scale_does_not_move_or_remove_anything(self):
        original=copy.deepcopy(self.cand)
        _,cand,result=modify.apply(self.space,self.cand,[{'op':'resize','target':'table_2_0','scale':1.5}])
        self.assertFalse(result['applied'])
        self.assertEqual(cand,original)

    def test_blocked_move_is_refused_with_alternatives_only(self):
        original = copy.deepcopy(self.cand)
        space, cand, result = modify.apply(self.space, self.cand, [{'op': 'move', 'target': 'table_2_0', 'dx': .9, 'dy': 0.}])
        self.assertFalse(result['applied'])
        self.assertTrue(result['failed'][0]['message'])
        self.assertEqual([f['center'] for f in cand['furniture']], [f['center'] for f in original['furniture']])
        for alt in result['alternatives']:
            _, moved, r = modify.apply(self.space, self.cand, alt['ops'])
            self.assertTrue(r['applied'])
            same = [f['id'] for f, o in zip(moved['furniture'], original['furniture']) if f['center'] == o['center']]
            self.assertIn('table_2_1', same)


if __name__ == '__main__':
    unittest.main()
