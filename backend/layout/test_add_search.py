"""첫 배치 후보가 안전하지 않아도 뒤의 가능한 자리를 찾는다."""
import copy
import json
from pathlib import Path
import unittest

import ax_bridge
import audit

SOURCE=Path('D:/cafe-preset/c1_review/kitchen_priority_5plans_v2_1211')

@unittest.skipUnless((SOURCE/'01.json').exists(),'검토 평면 데이터 없음')
class AddSearchTests(unittest.TestCase):
    def test_original_plans_have_safe_extra_table(self):
        for number in ('01','02','04'):
            row=json.loads((SOURCE/(number+'.json')).read_text(encoding='utf-8'))
            with self.subTest(space=number):
                s,c,r=ax_bridge.apply_checked(copy.deepcopy(row['space']),copy.deepcopy(row['cand']),
                    [{'op':'set_seats','delta':2}])
                self.assertEqual(len(c['seats']),len(row['cand']['seats'])+2,r['failed'])
                bad,_=audit.audit_cand(row['spec'],s,c,0,True)
                self.assertFalse([b for b in bad if b[0] in audit.MUST_CHECKS])

if __name__=='__main__':unittest.main()
