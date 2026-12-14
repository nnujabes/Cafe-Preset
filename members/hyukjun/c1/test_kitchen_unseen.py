"""Claude가 별도로 만든 새 12평면: 기존 5개에 맞춘 규칙의 회귀를 막는다."""
import copy
import json
from pathlib import Path
import unittest

import audit
import counter_place
import kitchen_geometry
import kitchen_space
import partition
import review_kitchen_plans
import synth_to_space
import zones

FIXTURES=json.loads((Path(__file__).parent/'fixtures/kitchen_unseen_12.json').read_text(encoding='utf-8'))

class UnseenKitchenTests(unittest.TestCase):
    def test_showcase_origin_is_explicit_and_observed_one_is_not_discarded(self):
        source,_=counter_place.ensure(synth_to_space.convert(FIXTURES[1]['spec']))
        shows=[o for o in source['objects'] if o['type']=='showcase']
        self.assertTrue(shows)
        self.assertTrue(all(o.get('placement_source')=='generated' for o in shows))
        source['objects']=[o for o in source['objects'] if o['type']!='showcase']
        prepared,_=kitchen_space.prepare(source)
        observed=copy.deepcopy(shows[0]);observed.pop('placement_source',None)
        observed['size']=[100,100,1]
        original=copy.deepcopy(prepared)
        with self.assertRaisesRegex(ValueError,'현장 쇼케이스'):
            kitchen_space._attach_showcases(prepared,[observed])
        self.assertEqual(prepared,original)
        generated={**observed,'placement_source':'generated'}
        result,note=kitchen_space._attach_showcases(prepared,[generated])
        self.assertIn('제외',note)
        self.assertEqual(result,original)

    def test_twelve_new_shapes_preserve_source_and_pass_independent_checks(self):
        for fixture in FIXTURES:
            with self.subTest(case=fixture['id']):
                original=copy.deepcopy(fixture['spec'])
                space,cand,result=review_kitchen_plans.generate(fixture['spec'],fixture['style'])
                self.assertEqual(fixture['spec'],original)
                self.assertIsNotNone(cand,result['reason'])
                self.assertEqual(result['mandatory'],[],result)
                self.assertEqual(kitchen_geometry.validate(space),[])
                bad,measured=audit.audit_cand(original,space,cand,0,True)
                self.assertFalse([b for b in bad if b[0] in audit.MUST_CHECKS])
                self.assertGreaterEqual(measured['hall_access_ratio'],.8)

    def test_generated_showcase_never_stays_at_its_old_location_unannounced(self):
        fixture=FIXTURES[3]
        source,_=counter_place.ensure(synth_to_space.convert(fixture['spec']))
        before=copy.deepcopy(source)
        result,note=kitchen_space.prepare(source)
        self.assertEqual(source,before)
        shows=[o for o in result['objects'] if o['type']=='showcase']
        if not shows:self.assertIn('제외',note)
        else:self.assertEqual(kitchen_geometry.validate(result),[])
        f0=partition.counter_frame(next(o for o in before['objects'] if o['type']=='counter'),zones.room_poly(before))[2]
        f1=partition.counter_frame(next(o for o in result['objects'] if o['type']=='counter'),zones.room_poly(result))[2]
        self.assertGreater(sum(a*b for a,b in zip(f0,f1)),.99)

    def test_old_floating_kitchen_is_rejected(self):
        source=synth_to_space.convert(FIXTURES[5]['spec'])
        source,_=counter_place.ensure(source)
        source['objects']=[o for o in source['objects'] if o['type']!='showcase']
        source,_=kitchen_space.prepare(source)
        for point in source['kitchen']['polygon']:
            point[0]+=1;point[1]-=1
        for obj in source['objects']:
            obj['center'][0]+=1;obj['center'][1]-=1
        self.assertTrue(kitchen_geometry.validate(source))

if __name__=='__main__':unittest.main()
