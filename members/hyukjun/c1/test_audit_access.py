"""공통 규칙 검사: 막힌 길·회전 공간·의자 여유의 반례 시험."""
import copy
import unittest
from types import SimpleNamespace

import numpy as np
from shapely.geometry import box

import audit as A
import layout
import metrics
import synth_to_space
import test_spaces as TS
import zones as Z


class AccessTests(unittest.TestCase):
    def grid(self):
        inside = np.zeros((160, 160), dtype=bool)
        inside[1:-1, 1:-1] = True
        entrance = np.zeros_like(inside)
        entrance[15:35, 15:35] = True
        return SimpleNamespace(inside=inside, entrance=entrance)

    def test_queue_blocks_only_passage(self):
        g = self.grid()
        occupied = np.zeros_like(g.inside)
        occupied[:, 78:82] = True
        occupied[60:100, 78:82] = False
        self.assertTrue(A.connected_walk(g, occupied, 0.9)[80, 120])
        occupied[60:100, 78:82] = True
        self.assertFalse(A.connected_walk(g, occupied, 0.9)[80, 120])

    def test_narrow_gap_cannot_connect_rooms(self):
        g = self.grid()
        occupied = np.zeros_like(g.inside)
        occupied[:, 78:82] = True
        occupied[72:88, 78:82] = False  # 0.8 m
        self.assertFalse(A.connected_walk(g, occupied, 0.9)[80, 120])

    def test_empty_entrance_is_not_reachable(self):
        g = self.grid()
        g.entrance[:] = False
        self.assertFalse(A.connected_walk(g, np.zeros_like(g.inside), 0.9).any())

    def test_route_reserves_one_path_not_entire_hall(self):
        g = self.grid()
        walk = A.connected_walk(g, np.zeros_like(g.inside), 1.2)
        target = np.zeros_like(walk)
        target[120:130, 120:130] = True
        route = A.main_route(g, walk, target)
        self.assertTrue((route & target).any())
        self.assertLess(route.sum(), walk.sum() / 2)
        self.assertFalse(A.main_route(g, walk, np.zeros_like(walk)).any())

    def candidate(self, x=4, y=4):
        spec = TS.spec('access', 1, [[0, 0], [8, 0], [8, 8], [0, 8]],
                       [TS.door('wall_0', 2, 1.4)], [])
        space = synth_to_space.convert(spec)
        planner = layout.Planner(space, Z.zone_geoms(space), 'w')
        table = planner.make('table_2', x, y, 0)
        cand = {'style': 'white_minimal', 'furniture': [table],
                'seats': [{'pos': list(p), 'furniture': table['id']} for p in layout.seat_points(table)]}
        return space, cand

    def test_chair_pull_near_wall(self):
        space, cand = self.candidate(0.7, 4)
        hits, _ = A.chair_clearance(cand, box(0, 0, 8, 8), [])
        self.assertTrue(hits)
        space, cand = self.candidate()
        self.assertFalse(A.chair_clearance(cand, box(0, 0, 8, 8), [])[0])

    def test_rotation_needs_access_not_only_empty_floor(self):
        space, cand = self.candidate(6, 4)
        self.assertTrue(A.measure(space, cand)['turn'])
        barrier = {'id': 'partition_99', 'type': 'partition', 'center': [4, 4, 0.7],
                   'size': [0.1, 8, 1.4], 'rot_z': 0, 'seats': 0}
        blocked = copy.deepcopy(cand)
        blocked['furniture'].append(barrier)
        self.assertFalse(A.measure(space, blocked)['turn'])
        self.assertFalse(A.measure(space, blocked)['queue_ok'])
        self.assertFalse(metrics.measure(space, blocked)['wheelchair_turn'])

    def test_metrics_follow_entrance_obstruction(self):
        space, cand = self.candidate(4, 4)
        result = metrics.measure(space, cand)
        self.assertIsNone(result['main_aisle_m'])
        self.assertEqual(result['entrance_clear_m'], 3.0)
        self.assertTrue(result['wheelchair_turn'])
        cand['furniture'][0]['center'][:2] = [2, 1.5]
        self.assertLess(metrics.measure(space, cand)['entrance_clear_m'], 1.5)


if __name__ == '__main__':
    unittest.main()
