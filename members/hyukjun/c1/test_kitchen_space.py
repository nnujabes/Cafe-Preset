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
        s = synth_to_space.convert(TS.spaces()[name])
        s['kitchen'] = K.plan(s)
        return s

    def test_four_shapes_have_real_staff_access_to_every_station(self):
        for name in ('T2', 'T3', 'T4', 'T5'):
            with self.subTest(name=name):
                s = self.space(name)
                self.assertTrue(metrics.staff_access(s, {'furniture': s['objects']}))
                self.assertTrue(Z.room_poly(s).buffer(.005).covers(Polygon(s['kitchen']['polygon'])))
                self.assertAlmostEqual(LineString(s['kitchen']['entry']).length, 1)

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
        self.assertEqual(len(items), 7)
        kinds = {e['kind'] for e in items}
        self.assertTrue({'table_fridge', 'bar_sink', 'hand_sink', 'prep_table'} <= kinds)
        self.assertFalse(kinds & {'fridge_4door', 'freezer', 'work_oven', 'storage_shelf', 'dishwasher'})

    def test_plan_preserves_fixed_counter_and_source(self):
        s = synth_to_space.convert(TS.spaces()['T2'])
        before = copy.deepcopy(s)
        K.plan(s)
        self.assertEqual(s, before)
        with self.assertRaises(ValueError):
            K.plan(synth_to_space.convert(TS.spaces()['T1']))


if __name__ == '__main__':
    unittest.main()
