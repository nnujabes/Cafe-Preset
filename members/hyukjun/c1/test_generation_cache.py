"""반복 계산을 줄여도 다른 장애물·경로·의자 여유가 섞이지 않는지 검사."""
import copy
import unittest
from unittest.mock import patch
import numpy as np
import layout
import synth_to_space
import test_spaces as TS
import zones
import kitchen_space

class CacheTests(unittest.TestCase):
    def setUp(self):
        layout._ROUTE_CACHE.clear()
        self.space=synth_to_space.convert(TS.spaces()['T2'])

    def planner(self,space=None):
        s=space or self.space
        return layout.Planner(s,zones.zone_geoms(s),'w')

    def test_route_reuses_only_identical_geometry_and_isolates_mutation(self):
        first=self.planner();target=(8.,3.)
        width=first.reserve_main(target)
        self.assertIsNotNone(width)
        expected=first.main_path.copy()
        second=self.planner()
        with patch.object(second,'_compute_reserve_main',side_effect=AssertionError('cache miss')):
            self.assertEqual(second.reserve_main(target),width)
        np.testing.assert_array_equal(second.main_path,expected)
        self.assertEqual(second.flow,first.flow)
        second.main_path[:]=False
        third=self.planner();third.reserve_main(target)
        np.testing.assert_array_equal(third.main_path,expected)
        changed=copy.deepcopy(self.space)
        changed['columns'].append({'id':'column_99','center':[8,2],
                                   'size':[.5,.5],'rot_z':0})
        fourth=self.planner(changed)
        with patch.object(fourth,'_compute_reserve_main',wraps=fourth._compute_reserve_main) as compute:
            fourth.reserve_main(target)
            self.assertEqual(compute.call_count,1)

    def test_table_pull_masks_keep_dimensions_and_rotation_separate(self):
        p=self.planner()
        f={'id':'table_2_0','type':'table_2','center':[6,3,.375],'size':[1.4,.9,.75],'rot_z':0}
        base=p._pull_mask(f)
        self.assertIsNotNone(base)
        self.assertFalse(base.flags.writeable)
        rotated={**f,'rot_z':90}
        other=p._pull_mask(rotated)
        self.assertFalse(np.array_equal(base,other))
        np.testing.assert_array_equal(p._pull_mask(f),p._compute_pull_mask(f))

    def test_guest_search_cache_never_reuses_a_changed_door(self):
        kitchen_space._GUEST_TABLE_CACHE.clear()
        before=copy.deepcopy(self.space)
        with patch.object(kitchen_space,'_find_guest_table',wraps=kitchen_space._find_guest_table) as search:
            result=kitchen_space._guest_table_possible(self.space)
            self.assertEqual(kitchen_space._guest_table_possible(copy.deepcopy(self.space)),result)
            self.assertEqual(search.call_count,1)
            changed=copy.deepcopy(self.space)
            door=next(o for o in changed['openings'] if o.get('is_entrance'))
            door['offset']+=.1
            kitchen_space._guest_table_possible(changed)
            self.assertEqual(search.call_count,2)
        self.assertEqual(self.space,before)

if __name__=='__main__':unittest.main()
