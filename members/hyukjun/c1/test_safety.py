"""최종 가구 세트 축소를 독립 audit·공간 형식 검사로 확인."""
import unittest
import copy

import audit
import layout
import safety
import synth_to_space
import test_spaces as TS
import zones as Z


class SafetyTests(unittest.TestCase):
    def scene(self, bad=False):
        sp = TS.spec('repair', 0, [[0, 0], [8, 0], [8, 8], [0, 8]],
                     [TS.door('wall_0', 4)], [])
        space = synth_to_space.convert(sp)
        geoms = Z.zone_geoms(space)
        space['zones'] = Z.zones_json(geoms)
        p = layout.Planner(space, geoms, 'w')
        fs = [p.make('table_4', 5, 4, 0)]
        if bad:
            fs.append(p.make('table_4', .65, 4, 0))
        seats = [{'id': f's_{i}', 'pos': list(pt), 'zone': 'inner', 'area_type': 'group',
                  'furniture': f['id'], 'seat_type': f['type']}
                 for i, (f, pt) in enumerate((f, pt) for f in fs for pt in layout.seat_points(f))]
        cand = {'candidate_id': 'a', 'store_id': space['meta']['store_id'],
                'base_version': space['meta']['version'], 'revision': 1, 'style': 'white_minimal',
                'furniture': fs, 'seats': seats, 'speakers': [], 'changed_objects': [f['id'] for f in fs],
                'removed_objects': [], 'metrics': {'seats': len(seats), 'min_aisle_m': 1.}}
        return sp, space, cand

    def test_safe_candidate_is_unchanged(self):
        _, space, cand = self.scene()
        result, notes = safety.repair(space, cand)
        self.assertEqual(result, cand)
        self.assertEqual(notes, [])

    def test_wall_collision_removed_as_whole_set_without_orphan_seats(self):
        sp, space, cand = self.scene(True)
        original = copy.deepcopy(cand)
        result, notes = safety.repair(space, cand)
        self.assertEqual(len(result['seats']), 8)  # 위험 세트를 빼고 안전한 자리로 다시 채움
        self.assertFalse(any(f['center'][:2] == [.65, 4] for f in result['furniture']))
        self.assertEqual(len(cand['seats']), 8)  # 입력 후보는 보존
        self.assertEqual(cand, original)
        self.assertTrue(notes)
        self.assertEqual(result['metrics']['seats'], len(result['seats']))
        ids = {f['id'] for f in result['furniture']}
        self.assertTrue(all(q['furniture'] in ids for q in result['seats']))
        problems, _ = audit.audit_cand(sp, space, result, 8, False)
        self.assertFalse([p for p in problems if p[0] in audit.MUST_CHECKS], problems)

    def test_nonchair_body_collision_removes_decor_before_seats(self):
        _, space, cand = self.scene()
        p = layout.Planner(space, Z.zone_geoms(space), 'w')
        plant = p.make('plant', 5, 4, 0)
        cand['furniture'].append(plant)
        cand['changed_objects'].append(plant['id'])
        self.assertIn(plant['id'], safety.Inspector(space, cand).measure(cand)['invalid'])
        result, _ = safety.repair(space, cand)
        self.assertEqual(len(result['seats']), 4)
        self.assertNotIn(plant['id'], {f['id'] for f in result['furniture']})


if __name__ == '__main__':
    unittest.main()
