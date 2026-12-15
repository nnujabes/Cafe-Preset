"""검토 평면의 테이블/좌석 감소→증가 왕복과 후보 이력 형식을 검증한다."""
import copy
import json
import os
from pathlib import Path
import unittest

import audit
import ax_bridge as B
import zones as Z

SOURCE=Path(os.environ.get('CAFE_REVIEW_SOURCE',str(Path(__file__).parent/'fixtures/kitchen_verified')))


@unittest.skipUnless((SOURCE/'05.json').exists(),'검토 평면 데이터 없음')
class SeatRestoreTests(unittest.TestCase):
    def test_all_five_plans_and_three_styles_restore_their_seat_count(self):
        for number in ('01','02','03','04','05'):
            row=json.loads((SOURCE/(number+'.json')).read_text(encoding='utf-8'))
            for style in ('white_minimal','vintage_industrial','modern'):
                with self.subTest(space=number,style=style):
                    s,c=copy.deepcopy(row['space']),copy.deepcopy(row['cand'])
                    if c['style']!=style:s,c,_=B.apply_checked(s,c,[{'op':'set_style','value':style}])
                    before=len(c['seats'])
                    s,c,r=B.apply_checked(s,c,[{'op':'set_seats','delta':'-'}])
                    self.assertEqual(len(c['seats']),before-2)
                    self.assertTrue(c['seat_reserve'])
                    audit.VS.errs.clear()
                    audit.VS.shape_check(c,'candidate',audit.VS.schema('candidate.schema.json'))
                    self.assertFalse(audit.VS.errs)
                    s,c,r=B.apply_checked(s,c,[{'op':'set_seats','delta':'+'}])
                    self.assertFalse(r['failed'])
                    self.assertEqual(len(c['seats']),before)
                    problems,_=audit.audit_cand(row['spec'],s,c,0,True)
                    self.assertFalse([p for p in problems if p[0] in audit.MUST_CHECKS])

    def test_a_new_obstacle_prevents_blind_restoration(self):
        row=json.loads((SOURCE/'01.json').read_text(encoding='utf-8'))
        s,c,_=B.apply_checked(row['space'],row['cand'],[{'op':'set_seats','delta':'-'}])
        removed=c['seat_reserve'][-1]
        obstacle={'id':'plant_999','type':'plant','model':None,'center':list(removed['center']),
            'size':[.5,.5,1.2],'rot_z':0,'seats':0,'color':None}
        c['furniture'].append(obstacle)
        s,after,_=B.apply_checked(s,c,[{'op':'set_seats','delta':'+'}])
        self.assertEqual(next(f for f in after['furniture'] if f['id']=='plant_999'),obstacle)
        for f in after['furniture']:
            if f['type'] in ('table_2','table_4','armchair'):
                self.assertLess(Z.obj_poly(f).intersection(Z.obj_poly(obstacle)).area,.001)

    def test_one_seat_failure_has_a_verified_two_seat_alternative(self):
        row=json.loads((SOURCE/'01.json').read_text(encoding='utf-8'))
        s,c,r=B.apply_checked(row['space'],row['cand'],[{'op':'set_seats','delta':-1}])
        self.assertEqual(c,row['cand'])
        self.assertEqual(r['failed'][0]['reason'],'out_of_range')
        self.assertIn('줄이는',r['failed'][0]['message'])
        self.assertNotIn('놓을 빈자리',r['failed'][0]['message'])
        alt=r['alternatives'][0]
        _,after,result=B.apply_checked(s,c,alt['ops'])
        self.assertFalse(result['failed'])
        self.assertEqual(len(after['seats'])-len(c['seats']),alt['effect']['seats'])


if __name__=='__main__':unittest.main()
