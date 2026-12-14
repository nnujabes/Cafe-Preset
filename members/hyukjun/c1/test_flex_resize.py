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

    def test_move_neighbor_to_enlarge_selected_table_safely(self):
        original = copy.deepcopy(self.cand)
        self.assertEqual(safety.Inspector(self.space, self.cand).measure(self.cand)['penalty'], 0)
        space, cand, result = modify.apply(self.space, self.cand,
            [{'op': 'resize', 'target': 'table_2_0', 'scale': 1.2}])
        self.assertFalse(result['failed'])
        target = next(f for f in cand['furniture'] if f['id'] == 'table_2_0')
        neighbor = next(f for f in cand['furniture'] if f['id'] == 'table_2_1')
        self.assertEqual(target['center'], original['furniture'][1]['center'])
        self.assertEqual(target['top_size'], [.84, .84])
        self.assertNotEqual(neighbor['center'][:2], [3.95, 3])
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


if __name__ == '__main__':
    unittest.main()
