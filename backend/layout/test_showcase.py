"""카운터 옆 쇼케이스: 빠지지 않기, 카운터와 일체형, 소형 매장 좌석 보호 (12.14 혁준)."""
import copy
import json
import unittest
from pathlib import Path

import counter_place as CP
import kitchen_geometry
import kitchen_space as K
import metrics
import synth_to_space
import zones as Z
from test_real_input import rect

FIX = Path(__file__).parent / 'fixtures'


def fixture(i):
    name = 'unseen_12' if i[0] == 'n' else 'holdout_10'
    row = next(r for r in json.loads((FIX / f'kitchen_{name}.json').read_text(encoding='utf-8')) if r['id'] == i)
    space = synth_to_space.convert(row['spec'])
    space['objects'] = []
    return space


def two_doors():
    """시연 매장과 같은 조건: 10.6×7.55 m, 앞벽 양쪽 끝에 문 둘 → 카운터를 조금 옮겨야 쇼케이스가 들어감."""
    s = rect(10.6, 7.55)
    s['openings'][0].update(offset=9.713, w=1.02)
    s['openings'].append({**s['openings'][0], 'id': 'door_1', 'offset': .663, 'w': 1., 'is_entrance': False})
    return s


def prepared(space):
    return K.prepare(CP.ensure(copy.deepcopy(space))[0])


def shows(space):
    return [o for o in space['objects'] if o['type'] == 'showcase']


class ShowcaseTests(unittest.TestCase):
    def test_over_50_m2_always_gets_one_joined_showcase(self):
        for name, s in (('문 둘', two_doors()), ('8x8', rect(8., 8.)), ('5x14', rect(5., 14.)), ('h07', fixture('h07')), ('n07', fixture('n07'))):
            with self.subTest(name):
                out, note = prepared(s)
                self.assertEqual(len(shows(out)), 1, note)
                self.assertNotIn('제외', note)
                show = shows(out)[0]
                counter, _, c, u, f, length, depth, _ = K.frame(out)
                dx, dy = show['center'][0]-c[0], show['center'][1]-c[1]
                self.assertAlmostEqual(abs(dx*u[0]+dy*u[1]), (length+show['size'][0])/2, places=2)  # 틈 없음
                self.assertAlmostEqual(dx*f[0]+dy*f[1], 0, places=2)
                self.assertAlmostEqual(show['size'][1], depth)  # 앞뒤 폭 같음
                self.assertEqual(kitchen_geometry.validate(out), [])
                self.assertTrue(metrics.staff_access(out, {'furniture': out['objects']}))

    def test_small_store_keeps_seats_instead_of_the_showcase(self):
        out, note = prepared(fixture('n02'))  # 40 ㎡: 넣으면 0석
        self.assertEqual(shows(out), [])
        self.assertIn('제외', note)

    def test_counter_on_site_is_not_moved_for_a_showcase(self):
        source = CP.ensure(two_doors())[0]
        source['objects'] = [o for o in source['objects'] if o['type'] == 'counter']
        source['objects'][0].pop('placement_source')
        plain = K._prepare(copy.deepcopy(source))[0]
        out, _ = K.prepare(source)
        spot = lambda s: next(o['center'] for o in s['objects'] if o['type'] == 'counter')
        self.assertEqual(spot(out), spot(plain))

    def test_existing_showcase_fixture_is_not_doubled(self):
        s = two_doors()
        s['fixtures'] = [{'id': 'showcase_0', 'type': 'showcase'}]
        source = CP.ensure(s)[0]
        source['objects'] = [o for o in source['objects'] if o['type'] == 'counter']
        self.assertEqual(shows(K.prepare(source)[0]), [])


if __name__ == '__main__':
    unittest.main()
