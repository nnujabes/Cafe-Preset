"""공통 규칙 검사: 막힌 길·회전 공간·의자 여유의 반례 시험."""
import copy
import unittest
from types import SimpleNamespace

import numpy as np
from shapely.geometry import box

import audit as A
import layout
import counter_place
import metrics
import modify
import synth_to_space
import test_spaces as TS
import zones as Z


class AccessTests(unittest.TestCase):
    def planner(self):
        sp = TS.spec('pull', 0, [[0, 0], [8, 0], [8, 8], [0, 8]],
                     [TS.door('wall_0', 4, 1.2)], [])
        space = synth_to_space.convert(sp)
        return layout.Planner(space, Z.zone_geoms(space), 'w')

    def test_placement_rejects_table_chair_back_against_wall(self):
        for rot, x, y in ((0, .85, 4), (90, 4, .85)):
            with self.subTest(rot=rot):
                p = self.planner()
                f = p.make('table_2', x, y, rot)
                w, d = f['size'][:2]
                self.assertFalse(p.accept(f, w if rot == 0 else d, d if rot == 0 else w))
                self.assertEqual(p.items, [])

    def test_four_seat_diagonal_chair_corner_needs_side_clearance(self):
        p = self.planner()
        f = p.make('table_4', .65, 4, 0)
        hits, _ = A.chair_clearance({'furniture': [f], 'style': 'modern'}, p.g.room, [])
        self.assertEqual(hits, [f['id']])
        self.assertFalse(p.accept(f, *f['size'][:2]))

    def test_placement_keeps_usable_chair_pull_space(self):
        p = self.planner()
        f = p.make('table_2', 4, 4, 0)
        self.assertTrue(p.accept(f, *f['size'][:2]))
        # 실제 3D 의자로 다시 풀어 재는 독립 검사도 통과해야 함.
        hits, _ = A.chair_clearance({'furniture': [f], 'style': 'white_minimal'}, p.g.room, [])
        self.assertEqual(hits, [])
        j, i = p.g.ij(5.0, 4)
        self.assertTrue(p.furn[j, i])

    def test_modify_also_rejects_chair_pull_into_wall(self):
        p = self.planner()
        f = p.make('table_2', 4, 4, 0)
        state = modify.State(p.space, {'style': 'white_minimal', 'furniture': [f]})
        self.assertEqual(state.check(f, center=(.85, 4)), 'overlap_wall')
        self.assertIsNone(state.check(f, center=(4, 4)))

    def test_placement_does_not_walk_through_occupied_queue(self):
        p = self.planner()
        p.queue[:] = (p.g.Y > 3) & (p.g.Y < 4)
        f = p.make('table_2', 4, 6, 0)
        self.assertFalse(p.accept(f, *f['size'][:2]))
        clear = self.planner()
        f = clear.make('table_2', 4, 6, 0)
        self.assertTrue(clear.accept(f, *f['size'][:2]))

    def test_rotated_placement_also_checks_queue_and_chair_pull(self):
        p = self.planner()
        p.queue[:] = (p.g.Y > 3) & (p.g.Y < 4)
        f = p.make('table_2', 4, 6, 30)
        self.assertFalse(p.accept_mask(f, p.g.raster([Z.obj_poly(f)])))
        p = self.planner()
        f = p.make('table_2', .85, 4, 0)
        self.assertFalse(p.accept_mask(f, p.g.raster([Z.obj_poly(f)])))

    def test_turn_reservation_rejects_furniture_in_reserved_circle(self):
        p = self.planner()
        center = p.reserve_turn()
        self.assertIsNotNone(center)
        x, y = center
        j, i = p.g.ij(x, y)
        self.assertTrue(p.g.keep[j, i])
        f = p.make('table_2', x, y, 0)
        self.assertFalse(p.accept(f, *f['size'][:2]))
        f = p.make('plant', x, y, 0)
        self.assertFalse(p.accept(f, *f['size'][:2]))

    def test_diagonal_square_corner_is_not_a_reachable_approach(self):
        p = self.planner()
        walk = np.zeros_like(p.furn)
        j, i = p.g.ij(4, 4)
        walk[j, i] = True
        p.g.entrance = walk.copy()
        p._blocked = lambda furn, radius: ~walk
        x, y = p.g.xy(j, i)
        self.assertFalse(p.reachable([(x + .8, y + .8)], p.furn, .45))
        self.assertTrue(p.reachable([(x + .6, y)], p.furn, .45))

    def test_fixed_counter_can_make_staff_access_impossible(self):
        for name, expected in (('T1', False), ('T2', True)):
            with self.subTest(name=name):
                space = synth_to_space.convert(TS.spaces()[name])
                candidate = {'furniture': space['objects']}
                self.assertIs(metrics.staff_access(space, candidate), expected)

    def test_impossible_width_is_not_returned_as_recommendation(self):
        # 12.14: 최소 면적(27㎡)보다 넓지만 폭이 좁아 직원 출입이 안 되는 매장
        sp = TS.spec('impossible', 0, [[0,0],[2.5,0],[2.5,12],[0,12]],
                      [TS.door('wall_0',1.25,1.0)], [TS.counter(1.25,10.6,180,2.2)])
        space = synth_to_space.convert(sp)
        with self.assertRaisesRegex(layout.LayoutInfeasible, '직원 출입'):
            layout.make_candidates(space, {'style': 'recommend', 'purpose': {}})

    def test_generated_counter_does_not_cut_off_narrow_empty_shop(self):
        openings = [TS.glass('wall_0', 2.23, 4.21), TS.door('wall_0', 1.38, 1.27),
                    {**TS.door('wall_2', 2.71, .82), 'id': 'door_1', 'is_entrance': False},
                    {**TS.door('wall_2', 1.05, .89), 'id': 'door_2', 'is_entrance': False}]
        sp = TS.spec('empty_narrow', 0, [[0, 0], [4.53, 0], [4.53, 9.22], [0, 9.22]], openings, [])
        space, _ = counter_place.ensure(synth_to_space.convert(sp))
        counter = next(o for o in space['objects'] if o['type'] == 'counter')
        self.assertGreater(counter['center'][1], 9.22 / 2)
        self.assertTrue(metrics.staff_access(space, {'furniture': space['objects']}))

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
