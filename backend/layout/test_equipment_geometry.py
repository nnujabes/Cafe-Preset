"""장비 목록이 그대로 있어도 잘못된 실제 배치는 실패해야 한다."""
import copy
import json
from pathlib import Path
import unittest

import equipment
import equipment_check
import kitchen_space
import zones
from shapely.geometry import Polygon

SOURCE=Path('D:/cafe-preset/c1_review/kitchen_priority_5plans_v2_1211')


@unittest.skipUnless((SOURCE/'05.json').exists(),'검토 평면 데이터 없음')
class EquipmentGeometryTests(unittest.TestCase):
    def load(self,number='01'):
        d=json.loads((SOURCE/(number+'.json')).read_text(encoding='utf-8'))
        return d['space'],d['cand']

    def test_all_five_kitchens_have_valid_bodies_and_staff_access(self):
        for number in ('01','02','03','04','05'):
            with self.subTest(space=number):
                s,c=self.load(number)
                self.assertEqual(equipment_check.validate(s,equipment.place(s,c)[0],c),[])

    def test_tiny_counter_does_not_pass_merely_because_all_types_exist(self):
        s,c=self.load()
        next(o for o in s['objects'] if o['type']=='counter')['size']=[.5,.3,1.0]
        items,_=equipment.place(s,c)
        self.assertEqual(kitchen_space.check_inventory(items),[])
        self.assertTrue(equipment_check.validate(s,items,c))

    def test_overlapping_appliances_are_rejected(self):
        s,c=self.load();items=equipment.place(s,c)[0]
        fridge=next(e for e in items if e['kind']=='table_fridge')
        ice=next(e for e in items if e['kind']=='ice_maker')
        ice['center']=list(fridge['center'])
        self.assertTrue(any('서로 겹침' in t for t in equipment_check.validate(s,items,c)))

    def test_outside_room_is_rejected(self):
        s,c=self.load();items=equipment.place(s,c)[0]
        next(e for e in items if e['kind']=='table_fridge')['center'][0]+=50
        self.assertTrue(any('매장 밖' in t for t in equipment_check.validate(s,items,c)))

    def test_appliance_inside_shop_but_outside_kitchen_is_rejected(self):
        s,c=self.load();items=equipment.place(s,c)[0]
        fridge=next(e for e in items if e['kind']=='table_fridge')
        fridge['center'][:2]=[1.5,2.0]
        self.assertTrue(zones.room_poly(s).covers(zones.obj_poly(fridge)))
        self.assertFalse(Polygon(s['kitchen']['polygon']).covers(zones.obj_poly(fridge)))
        self.assertTrue(any('주방 밖' in t for t in equipment_check.validate(s,items,c)))

    def test_on_counter_unit_cannot_be_inside_the_counter_body(self):
        s,c=self.load();items=equipment.place(s,c)[0]
        next(e for e in items if e['kind']=='water_station')['center'][2]=.3
        self.assertTrue(any('상판 범위' in t for t in equipment_check.validate(s,items,c)))

    def test_closing_entry_is_rejected_even_with_all_appliances_present(self):
        s,c=self.load();k=s['kitchen']
        k['screens'].append({**k['screens'][0],'p1':k['entry'][0],'p2':k['entry'][1]})
        self.assertTrue(equipment_check.validate(s,equipment.place(s,c)[0],c))

    def test_missing_fridge_is_rejected_by_the_geometry_gate(self):
        s,c=self.load();items=[e for e in equipment.place(s,c)[0] if e['kind']!='table_fridge']
        self.assertTrue(any('필수 장비 누락' in t for t in equipment_check.validate(s,items,c)))

    def test_nothing_stands_on_a_sink_in_an_integrated_counter(self):
        case=next(r for r in json.loads((Path(__file__).parent/'fixtures/kitchen_holdout_10.json').read_text(encoding='utf-8')) if r['id']=='h04')
        import review_kitchen_plans
        space,cand,_=review_kitchen_plans.generate(case['spec'],case['style'])
        items=equipment.place(space,cand)[0]
        self.assertEqual(space['kitchen']['equipment_side'],'counter')
        self.assertEqual(equipment_check.validate(space,items,cand),[])
        sink=next(e for e in items if e['kind']=='hand_sink')
        next(e for e in items if e['kind']=='water_station')['center'][:2]=sink['center'][:2]
        self.assertTrue(any('개수대 위' in e for e in equipment_check.validate(space,items,cand)))


if __name__=='__main__':unittest.main()
