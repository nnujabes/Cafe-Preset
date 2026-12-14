"""영상에서 온 공간 JSON 처리: 벽 방향, 최소 면적, 카운터 중복, 기존 가구 (12.14)."""
import copy
import unittest

import layout
import rules as R
import zones as Z

REQ = {'style': 'recommend', 'purpose': {}, 'seats': None}


def rect(w, d):
    p = [[0., 0.], [w, 0.], [w, d], [0., d]]
    return {'meta': {'schema': 'space_json_v1.17 (12.14)', 'store_id': 'S99', 'version': 1, 'source': 'synthetic', 'purpose': None},
            'room': {'polygon': p, 'area_m2': w*d, 'ceiling_h': 2.8, 'ceiling_h_conf': 1., 'volume_m3': w*d*2.8,
                     'surfaces_area': {'floor': w*d, 'ceiling': w*d, 'wall': 2*(w+d)*2.8, 'glass': 0}, 'above': None},
            'walls': [{'id': f'wall_{i}', 'p1': p[i], 'p2': p[(i+1) % 4], 'h': 2.8, 'thickness': .1, 'material': None,
                       'neighbor': 'street' if i == 0 else 'unit', 'conf': 1.} for i in range(4)],
            'openings': [{'id': 'door_0', 'type': 'door', 'wall': 'wall_0', 'offset': w*.8, 'w': .9, 'h': 2.1, 'sill': 0.,
                          'conf': 1., 'is_entrance': True, 'glazed': True}],
            'columns': [], 'surfaces': {'floor': None, 'ceiling': None, 'floor_conf': 1., 'ceiling_conf': 1., 'floor_color': None, 'wall_color': None, 'ceiling_color': None}, 'lighting': {'brightness': 0, 'warmth': 0}, 'objects': [], 'speakers': [], 'zones': [], 'fixtures': [],
            'building': None, 'user_input': None}


def flip(space, ids):
    s = copy.deepcopy(space)
    for w in s['walls']:
        if w['id'] in ids:
            length = Z.wall_axes(w)[2]
            w['p1'], w['p2'] = w['p2'], w['p1']
            for o in s['openings']:
                if o['wall'] == w['id']:
                    o['offset'] = length - o['offset']
    return s


def box(kind, i, x, y, w, d, conf):
    return {'id': f'{kind}_{i}', 'type': kind, 'center': [x, y, .5], 'size': [w, d, 1.], 'rot_z': 0., 'color': None,
            'model': None, 'conf': conf}


class RealInputTests(unittest.TestCase):
    def test_flipped_walls_face_the_room_again(self):
        good = rect(8., 10.)
        bad = flip(good, {'wall_0', 'wall_2'})
        before = copy.deepcopy(bad)
        fixed = Z.face_walls_inward(bad)
        self.assertEqual(bad, before)  # 원본은 그대로
        self.assertEqual([(w['p1'], w['p2']) for w in fixed['walls']], [(w['p1'], w['p2']) for w in good['walls']])
        self.assertAlmostEqual(fixed['openings'][0]['offset'], good['openings'][0]['offset'])
        self.assertTrue(Z.zone_geoms(fixed)['entrance'])

    def test_inner_wall_is_not_turned(self):
        s = rect(8., 10.)
        s['walls'].append({**s['walls'][0], 'id': 'wall_4', 'p1': [4., 5.], 'p2': [2., 5.], 'neighbor': 'inner'})
        self.assertEqual(Z.face_walls_inward(s)['walls'], s['walls'])

    def test_small_store_is_not_recommended(self):
        with self.assertRaisesRegex(layout.LayoutInfeasible, '추천하지 않아요'):
            layout.make_candidates(rect(5., R.MIN_STORE_AREA/5 - .1), REQ)

    def test_registered_area_comes_first(self):
        s = rect(8., 10.)
        s['building'] = {'area_registered_m2': 20.}
        with self.assertRaisesRegex(layout.LayoutInfeasible, '전용면적이 20.0'):
            layout.make_candidates(s, REQ)

    def test_video_store_starts_empty(self):
        s = rect(8., 10.)
        s['objects'] = [box('counter', 0, 2., 8., 2., .7, .5), box('showcase', 0, 4., 8., 1.2, .6, .5),
                        {**box('counter', 1, 5., 8., 2., .7, .5), 'source': 'user'},
                        {**box('counter', 2, 5., 5., 2., .7, 1.), 'placement_source': 'generated'}]
        same, note = layout.empty_video_store(copy.deepcopy(s))
        self.assertEqual((same, note), (s, None))  # 합성 공간은 그대로
        s['meta']['source'] = 'video'
        s, note = layout.empty_video_store(s)
        self.assertEqual([o['id'] for o in s['objects']], ['counter_1', 'counter_2'])
        self.assertIn('showcase_0', note)

    def test_only_the_surest_counter_is_used(self):
        s = rect(8., 10.)
        s['objects'] = [box('counter', 0, 2., 8., 2., .7, .5), box('counter', 1, 5., 8., 2.4, .7, .9)]
        s, note = layout.single_counter(s)
        self.assertEqual([o['id'] for o in s['objects']], ['counter_1'])
        self.assertIn('counter_0', note)

    def test_movable_furniture_does_not_block_the_kitchen(self):
        s = flip(rect(8., 10.), {'wall_1', 'wall_3'})
        s['objects'] = [box('armchair', i, 1.+(i % 7), 1.5+(i//7)*1.2, .75, .75, .5) for i in range(49)]
        space, cands, _ = layout.make_candidates(s, REQ)
        self.assertEqual(len(cands), 3)
        for c in cands:
            self.assertGreater(c['metrics']['seats'], 0)
            self.assertTrue({o['id'] for o in s['objects']} <= set(c['removed_objects']))


if __name__ == '__main__':
    unittest.main()
