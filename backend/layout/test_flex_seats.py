"""홀을 막은 테이블 옮기기와, 새 테이블이 주방 가벽과 겹치지 않는지 확인한다."""
import copy
import json
import math
import pathlib
import unittest

from shapely.geometry import LineString

import audit
import ax_bridge
import review_kitchen_plans
import zones as Z

FIX = pathlib.Path(__file__).parent / 'fixtures'


class FlexSeatTests(unittest.TestCase):
    def test_row_of_tables_is_opened_before_adding_seats(self):
        row = json.loads((FIX / 'blocked_hall_05.json').read_text(encoding='utf-8'))
        space, cand = row['space'], row['cand']
        space, cand, _ = ax_bridge.apply_checked(space, cand, [{'op': 'remove', 'target': 'partition_0'}])
        original = copy.deepcopy(cand)
        self.assertLess(audit.measure(space, cand)['hall_access_ratio'], .5)
        s, c, r = ax_bridge.apply_checked(space, cand, [{'op': 'set_seats', 'delta': 2}])
        self.assertEqual(len(c['seats']), len(cand['seats']) + 2)
        self.assertGreaterEqual(audit.measure(s, c)['hall_access_ratio'], .8)
        self.assertTrue(any('옮겼어요' in n for n in r['notices']))
        old = {f['id']: f['center'] for f in cand['furniture']}
        for f in c['furniture']:
            if f['id'] in old:
                self.assertLessEqual(math.dist(f['center'][:2], old[f['id']][:2]), .61)
        self.assertEqual(cand, original)  # 찾는 동안 입력을 바꾸지 않음

    def test_added_table_never_touches_kitchen_screen(self):
        case = next(r for r in json.loads((FIX / 'kitchen_holdout_10.json').read_text(encoding='utf-8')) if r['id'] == 'h04')
        space, cand, _ = review_kitchen_plans.generate(case['spec'], case['style'])
        for _ in range(3):
            space, cand, r = ax_bridge.apply_checked(space, cand, [{'op': 'set_seats', 'delta': 2}])
            for f in cand['furniture']:
                if f['type'] in ('counter', 'showcase', 'pendant_light', 'rug'):
                    continue
                for w in space['kitchen']['screens']:
                    wall = LineString([w['p1'], w['p2']]).buffer(w['thickness'] / 2)
                    self.assertLess(Z.obj_poly(f).intersection(wall).area, 1e-6, (f['id'], w['id']))


if __name__ == '__main__':
    unittest.main()
