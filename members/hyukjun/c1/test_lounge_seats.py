"""좌석 감소 뒤 기존 탁자의 빈 좌석 복원과 장애물 보존을 검증한다."""
import copy
import unittest

import ax_bridge
import layout
import safety
import synth_to_space
import test_spaces as TS
import zones as Z


def fixture():
    space = synth_to_space.convert(TS.spec('lounge',90140,[[0,0],[8,0],[8,8],[0,8]],
        [TS.door('wall_0',4,1.2)],[]))
    geoms=Z.zone_geoms(space)
    cand,p=layout.candidate(space,space['zones'],geoms,'a','white_minimal',[],0,
        dividers=False,holes=False)
    table=p.low_table(4,4,0,.6,.6)
    chairs=[p.make('armchair',3.275,4,270),p.make('armchair',4.725,4,90)]
    cand['furniture']=[table,*chairs]
    cand['seats']=[{'id':f's_{i+1:02d}','pos':f['center'][:2], 'furniture':f['id'],
        'seat_type':'armchair','zone':'inner','area_type':'quiet'} for i,f in enumerate(chairs)]
    cand['metrics']['seats']=2
    return space,cand


class LoungeSeatTests(unittest.TestCase):
    def test_decrease_then_increase_uses_existing_table_and_new_ids(self):
        space,cand=fixture();original=copy.deepcopy(cand)
        s,c,r=ax_bridge.apply_checked(space,cand,[{'op':'set_seats','delta':'-'}])
        self.assertEqual(len(c['seats']),0)
        s,c,r=ax_bridge.apply_checked(s,c,[{'op':'set_seats','delta':'+'}])
        self.assertFalse(r['failed'])
        self.assertEqual(len(c['seats']),2)
        self.assertEqual(sum(f['type']=='bar_table' for f in c['furniture']),1)
        old={f['id'] for f in original['furniture'] if f['type']=='armchair'}
        new={f['id'] for f in c['furniture'] if f['type']=='armchair'}
        self.assertFalse(old & new)
        self.assertEqual(safety.Inspector(s,c).measure(c)['penalty'],0)
        self.assertEqual(cand,original)

    def test_blocked_old_position_is_not_restored_through_an_obstacle(self):
        space,cand=fixture()
        s,c,_=ax_bridge.apply_checked(space,cand,[{'op':'set_seats','delta':'-'}])
        plant={'id':'plant_99','type':'plant','model':None,'center':[3.275,4,.6],
            'size':[.5,.5,1.2],'rot_z':0,'seats':0,'color':None}
        c['furniture'].append(plant)
        s,c,r=ax_bridge.apply_checked(s,c,[{'op':'set_seats','delta':1}])
        self.assertEqual(len(c['seats']),1)
        self.assertEqual(next(f for f in c['furniture'] if f['id']=='plant_99'),plant)
        chair=next(f for f in c['furniture'] if f['type']=='armchair')
        self.assertLess(Z.obj_poly(chair).intersection(Z.obj_poly(plant)).area,.001)
        self.assertEqual(safety.Inspector(s,c).measure(c)['penalty'],0)

    def test_one_seat_request_does_not_create_a_two_seat_table(self):
        space,cand=fixture();before=copy.deepcopy(cand)
        _,after,result=ax_bridge.apply_checked(space,cand,[{'op':'set_seats','delta':1}])
        self.assertEqual(len(after['seats']),2)
        self.assertFalse(result['applied'])
        self.assertEqual(after,before)


if __name__=='__main__':unittest.main()
