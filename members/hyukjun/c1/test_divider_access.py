"""카운터만 닿는다고 홀 절반을 막는 칸막이를 허용하지 않는다."""
import unittest
import json
from pathlib import Path
import audit
import dividers
import layout
import synth_to_space
import test_spaces as TS
import zones as Z

class DividerAccessTests(unittest.TestCase):
    @unittest.skipUnless(Path('D:/cafe-preset/c1_review/kitchen_priority_5plans_v2_1211/05.json').exists(), '옛 검토 평면 없음')
    def test_old_trapezoid_is_rejected_by_independent_hall_audit(self):
        row=json.loads(Path('D:/cafe-preset/c1_review/kitchen_priority_5plans_v2_1211/05.json').read_text(encoding='utf-8'))
        bad, measured=audit.audit_cand(row['spec'],row['space'],row['cand'],0,True)
        self.assertLess(measured['hall_access_ratio'],.5)
        self.assertTrue(any(k=='객석 칸막이' for k,_ in bad))

    def test_divider_must_leave_the_back_hall_accessible(self):
        spec=TS.spec('split_hall',0,[[0,0],[8,0],[8,10],[0,10]],
                     [TS.door('wall_0',4,1.2)],[])
        space=synth_to_space.convert(spec)
        p=layout.Planner(space,Z.zone_geoms(space),'w')
        f=p.make('partition',4,5,0,size=(7.8,.1,1.1))
        self.assertFalse(dividers._try(p,f,None))
        self.assertEqual(p.items,[])

if __name__=='__main__':unittest.main()
