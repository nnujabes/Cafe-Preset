"""별도 주방: 구역 예약, 장비 접근, 가벽 출입, 원본 보존 반례."""
import copy
import unittest

from shapely.geometry import Polygon, LineString
import kitchen_space as K
import equipment as EQ
import metrics
import partition as PT
import synth_to_space
import test_spaces as TS
import zones as Z


class KitchenTests(unittest.TestCase):
    def space(self, name='T2'):
        return K.prepare(synth_to_space.convert(TS.spaces()[name]))[0]

    def test_four_shapes_have_real_staff_access_to_every_station(self):
        for name in ('T1', 'T2', 'T3', 'T4', 'T5'):
            with self.subTest(name=name):
                s = self.space(name)
                self.assertTrue(metrics.staff_access(s, {'furniture': s['objects']}))
                self.assertTrue(Z.room_poly(s).buffer(.005).covers(Polygon(s['kitchen']['polygon'])))
                self.assertAlmostEqual(LineString(s['kitchen']['entry']).length, K.ENTRY)

    def test_entire_kitchen_is_reserved_before_guest_layout(self):
        s = self.space()
        parts, blocked, _ = PT.plan(s)
        self.assertTrue(Polygon(s['kitchen']['polygon']).equals(blocked[0]))
        self.assertEqual(parts, s['kitchen']['screens'])
        self.assertTrue(all(p['door'] is None for p in parts))

    def test_closing_staff_entry_is_detected(self):
        s = self.space()
        a, b = s['kitchen']['entry']
        s['kitchen']['screens'].append(dict(s['kitchen']['screens'][0], p1=a, p2=b))
        self.assertFalse(metrics.staff_access(s, {'furniture': s['objects']}))

    def test_basic_profile_has_no_restaurant_inventory(self):
        items, _ = EQ.place(self.space(), {})
        self.assertEqual(len(items), 8)  # 기본 7개 + 20평 넘는 매장의 유리문 냉장고
        kinds = {e['kind'] for e in items}
        self.assertTrue({'table_fridge', 'bar_sink', 'hand_sink', 'prep_table'} <= kinds)
        self.assertFalse(kinds & {'fridge_4door', 'freezer', 'work_oven', 'storage_shelf', 'dishwasher'})

    def test_plan_preserves_fixed_counter_and_source(self):
        s = synth_to_space.convert(TS.spaces()['T2'])
        before = copy.deepcopy(s)
        proposed, note = K.prepare(s)
        self.assertEqual(s, before)
        self.assertNotEqual(proposed['objects'][0]['center'], s['objects'][0]['center'])
        self.assertIn('재계획', note)
        with self.assertRaises(ValueError):
            K.plan(synth_to_space.convert(TS.spaces()['T1']))

    def test_missing_fridge_is_a_failure(self):
        items, _ = EQ.place(self.space(), {})
        self.assertEqual(K.check_inventory(items), [])
        problems = K.check_inventory([e for e in items if e['kind'] != 'table_fridge'])
        self.assertTrue(any('냉장고' in text for text in problems))

    def test_independent_audit_rejects_missing_fridge(self):
        from unittest.mock import patch
        import audit
        import layout
        s = self.space()
        geoms = Z.zone_geoms(s)
        cand, _ = layout.candidate(s, s['zones'], geoms, 'a', 'white_minimal', [], 0,
                                    dividers=False, holes=False)
        items, _ = EQ.place(s, cand)
        without_fridge = [e for e in items if e['kind'] != 'table_fridge']
        with patch.object(EQ, 'place', return_value=(without_fridge, [])):
            failures, _ = audit.audit_cand(TS.spaces()['T2'], s, cand, 0, True)
        self.assertTrue(any(k == '주방 필수 장비' and 'table_fridge' in text for k, text in failures))

    def test_front_screen_joins_counter_and_return_without_gaps(self):
        from shapely.ops import unary_union
        s = self.space()
        counter, _, _, u, f, length, depth, at = K.frame(s)
        lo, hi = s['kitchen']['service_span']
        screen = unary_union([LineString([w['p1'], w['p2']]).buffer(w['thickness']/2, cap_style=2)
                              for w in s['kitchen']['screens']])
        screen = unary_union([screen] + [Z.obj_poly(o).buffer(1e-6) for o in s['objects'] if o['type'] == 'showcase'])  # 12.14: 쇼케이스가 카운터와 가벽 사이를 이음
        self.assertEqual(screen.geom_type, 'MultiPolygon')  # 직원 출입구는 열려 있음
        # Both serving-counter ends meet the enclosing screen or the showcase.
        for sign in (-1, 1):
            from shapely.geometry import Point
            self.assertLess(screen.distance(Point(at(sign*length/2, depth/2))), .001)
        self.assertTrue(all(e['region'] == 'kitchen' for e in EQ.place(s, {})[0]
                            if e['kind'] in {'table_fridge', 'bar_sink', 'hand_sink'}))

    def test_narrow_room_uses_vertical_counter_with_integrated_equipment(self):
        s = self.space('T1')
        counter = s['objects'][0]
        self.assertAlmostEqual(counter['rot_z'] % 180, 90)
        self.assertEqual(s['kitchen']['equipment_side'], 'counter')
        self.assertGreaterEqual(counter['size'][0], sum(e[1] for e in K.UNITS)-1e-6)
        items,_ = EQ.place(s,{})
        self.assertEqual(K.check_inventory(items), [])
        self.assertTrue(all(Z.obj_poly(counter).buffer(.001).covers(Z.obj_poly(e))
                            for e in items if e['region']=='under_counter'))
        self.assertTrue(metrics.staff_access(s,{'furniture':s['objects']}))
        _, blocked, _ = PT.plan(s)
        self.assertEqual(len(blocked), 1)
        import layout
        grid = layout.Grid(s,Z.zone_geoms(s))
        apron = grid.raster([Polygon(s['kitchen']['entry_approach'])])
        self.assertTrue((grid.keep & apron).any())
        self.assertFalse((grid.solid & apron).any())


if __name__ == '__main__':
    unittest.main()
