"""안전 치수와 별개인 연출 비교의 반례. python -m unittest test_composition."""
import unittest

import composition as C
import synth_to_space
import test_spaces as TS
import strategy
import optimize


class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.space = synth_to_space.convert(TS.spec('design', 0,
            [[0, 0], [10, 0], [10, 10], [0, 10]],
            [TS.door('wall_0', 5)], [TS.counter(5, 8.65, 180)]))

    def furniture(self, t, x, y, height=.8):
        return {'id': f'{t}_{x}_{y}', 'type': t, 'center': [x, y, height / 2],
                'size': [1.6, .7, height], 'rot_z': 0}

    def score(self, fs, style='white_minimal'):
        return C.evaluate(self.space, {'style': style, 'furniture': self.space['objects'] + fs})

    def test_ordered_repetition_beats_scattered_tables(self):
        row = [self.furniture('table_2', x, 4) for x in (2, 5, 8)]
        scatter = [self.furniture('table_2', x, y) for x, y in ((2, 2), (5, 4), (8, 7))]
        self.assertGreater(self.score(row)['score'], self.score(scatter)['score'])

    def test_regular_spacing_beats_uneven_spacing(self):
        regular = [self.furniture('table_2', x, 4) for x in (2, 5, 8)]
        uneven = [self.furniture('table_2', x, 4) for x in (2, 3.5, 8)]
        self.assertGreater(self.score(regular)['rhythm'], self.score(uneven)['rhythm'])

    def test_tall_shelf_hides_counter_but_low_table_does_not(self):
        low = self.score([self.furniture('shelf', 5, 4, .6)])
        tall = self.score([self.furniture('shelf', 5, 4, 1.8)])
        self.assertEqual(low['order_visibility'], 1.)
        self.assertEqual(tall['order_visibility'], 0.)

    def test_modern_lounge_prefers_inner_depth(self):
        front = self.score([self.furniture('armchair', 2, 2)], 'modern')
        inner = self.score([self.furniture('armchair', 2, 8)], 'modern')
        self.assertGreater(inner['quiet_depth'], front['quiet_depth'])

    def test_narrow_strategy_keeps_distinct_style_furniture(self):
        narrow = synth_to_space.convert(TS.spaces()['T1'])
        white = strategy.pattern_for(['bench', 'table_2'], narrow, 'white_minimal')
        modern = strategy.pattern_for(['lounge', 'bench', 'table_2'], narrow, 'modern')
        vintage = strategy.pattern_for(['bar', 'bench', 'communal'], narrow, 'vintage_industrial')
        self.assertNotIn('bar', white)
        self.assertEqual(modern[0], 'sofa_set')
        self.assertIn('bar', vintage)
        self.assertNotIn('communal', vintage)

    def test_unsafe_high_design_score_cannot_beat_safe_candidate(self):
        def row(score, aisle, main):
            return score, {'metrics': {'min_aisle_m': aisle}}, {'main_ok': main}
        safe = row(1., .9, True)
        self.assertGreater(optimize.candidate_rank(safe), optimize.candidate_rank(row(100., .85, True)))
        self.assertGreater(optimize.candidate_rank(safe), optimize.candidate_rank(row(100., 1.2, False)))


if __name__ == '__main__':
    unittest.main()
