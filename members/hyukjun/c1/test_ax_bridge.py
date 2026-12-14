"""병수 저장 출력 41개로 C1 경계·분기·원문 전달 검사. 모델을 새로 돌리지 않음."""
import copy
import json
import pathlib
import importlib.util
import unittest
from unittest.mock import patch

import ax_bridge as B
import metrics
import optimize
import safety
import audit
from replay_ax_samples import fixture

SAMPLES = pathlib.Path(__file__).resolve().parents[2] / 'yappang/ax/c1_link'


class BridgeTests(unittest.TestCase):
    def test_saved_outputs_keep_every_field_and_route(self):
        count = 0
        rejected = []
        for path in sorted(SAMPLES.glob('ax_*_samples.jsonl')):
            for line in path.read_text(encoding='utf-8').splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                raw = row['ax_output']
                count += 1
                with self.subTest(id=row['id']):
                    try:
                        value = B.normalize(raw)
                    except ValueError:
                        rejected.append(row['id'])
                        continue
                    self.assertEqual(value, raw)
                    space, candidate = {'meta': {}}, {'candidate_id': 'a'}
                    with patch.object(B.layout, 'make_candidates', return_value=(space, [], [])) as make, \
                         patch.object(B, 'apply_checked', return_value=(space, candidate, {'applied': [], 'notices': []})) as modify, \
                         patch.object(B, 'context', return_value={}), \
                         self.subTest(intent=value['intent']):
                        before = copy.deepcopy(raw)
                        result = B.apply(space, candidate, raw)
                        self.assertEqual(raw, before)
                        if value['intent'] == 'requirements':
                            make.assert_called_once_with(space, raw)
                            modify.assert_not_called()
                        elif value['intent'] == 'modify':
                            kept, dropped, _ = B.split_ops(raw['ops'], candidate)
                            if kept:
                                modify.assert_called_once_with(space, candidate, kept)
                            else:
                                modify.assert_not_called()
                            if dropped:
                                rejected.append(row['id'])
                            self.assertEqual(result['dropped'], dropped)
                            make.assert_not_called()
                        else:
                            make.assert_not_called()
                            modify.assert_not_called()
                            self.assertFalse(result['changed'])
        self.assertEqual(count, 41)
        # 저장된 run8a m18은 delta 대신 value:30. 병수 기록에도 명세 밖 출력으로 명시.
        # 12.11: 출력 전체를 버리지 않고 그 명령만 뺌 (dropped)
        self.assertEqual(rejected, ['m18_t1'])

    def test_answer_does_not_modify_layout(self):
        with patch.object(B.layout, 'make_candidates') as make, patch.object(B.modify, 'apply') as modify:
            result = B.apply({}, None, {'intent': 'answer', 'topic': 'roasting', 'text': '설명'})
            self.assertFalse(result['changed'])
            make.assert_not_called()
            modify.assert_not_called()

    def test_bad_move_cannot_reach_executor(self):
        with patch.object(B.modify, 'apply') as modify, patch.object(B, 'context', return_value={}):
            out = B.apply({}, {}, {'intent': 'modify', 'ops': [{'op': 'move', 'target': 'table_2_0', 'dx': float('nan'), 'dy': 0}]})
            modify.assert_not_called()
            self.assertFalse(out['changed'])
            self.assertEqual(out['dropped'][0]['reason'], 'unsupported')

    def test_missing_semantics_are_explicit(self):
        req = {'purpose': {'customer': 'student', 'stay': 'long_work', 'price': 'mid',
                           'extras': ['pet', 'roasting', 'large_table']}, 'budget_krw': 1000000}
        self.assertEqual(B.pending(req), ['purpose.customer', 'purpose.price', 'purpose.extras.roasting',
                                         'purpose.extras.large_table', 'purpose.extras.pet.spacing',
                                         'purpose.extras.pet.leash_anchor', 'budget_krw'])

    def test_explicit_20_seats_not_reduced_for_takeout_or_style(self):
        space, cand = fixture()
        info = {'tried': 1, 'name': 'test', 'score': 1, 'main_ok': True, 'window': 2}
        with patch.dict('os.environ', {'CAFE_C1_WORKERS':'1'}), \
             patch.object(optimize, 'best', side_effect=lambda *a: (copy.deepcopy(cand), info)) as best, \
             patch.object(metrics, 'measure', return_value={}), \
             patch.object(metrics, 'staff_access', return_value=True), \
             patch.object(safety, 'repair', side_effect=lambda s, c: (c, [])), \
             patch.object(safety.Inspector, 'measure', return_value={'penalty': 0,'main':True}), \
             patch.object(audit,'audit_cand',return_value=([],{})):
            B.apply(space, None, {'intent': 'requirements', 'purpose': {'stay': 'takeout'},
                                  'style': 'recommend', 'seats': 20, 'mods': []})
            self.assertEqual([c.args[5] for c in best.call_args_list], [20, 20, 20])

    def test_real_ax_client_prompt_signature_and_current_selection(self):
        path = SAMPLES.parent / 'client/ax_client.py'
        spec = importlib.util.spec_from_file_location('cafe_ax_client_test', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        space, cand = fixture()
        prompt = B.system_prompt(module.AXClient, space, cand, 'table_2_3')
        self.assertIn('선택한 물체: table_2_3', prompt)
        self.assertIn('현재: style=white_minimal, seats=24', prompt)
        self.assertIn('방향 기준: 입구에서 매장 안을 바라본 방향', prompt)
        self.assertIn('선택한 물체: 없음', B.system_prompt(module.AXClient, space, cand, 'deleted_0'))
        self.assertTrue(B.system_prompt(module.AXClient, space).startswith('TASK=requirements\n공간: '))


if __name__ == '__main__':
    unittest.main()


class SplitOpsTests(unittest.TestCase):
    """12.11 명령별 거르기: 되는 것은 반영, 안 되는 것만 이유와 함께 뺌."""
    cand = {'style': 'white_minimal', 'furniture': [
        {'id': 'table_2_3', 'type': 'table_2', 'model': 'table_2_marble_w', 'size': [0.6, 0.6, 0.75]},
        {'id': 'sofa_0', 'type': 'sofa', 'model': 'sofa_fabric_w', 'size': [1.6, 0.8, 0.8]}]}

    def test_add_without_position_uses_c1_search_and_missing_count_defaults_to_one(self):
        kept,dropped,notes=B.split_ops([{'op':'add','type':'sofa'}],self.cand)
        self.assertEqual(kept,[{'op':'add','type':'sofa','count':1}])
        self.assertFalse(dropped)
        self.assertTrue(any('빈자리' in note for note in notes))
        kept,dropped,_=B.split_ops([{'op':'add','type':'sofa','count':0}],self.cand)
        self.assertFalse(kept)
        self.assertTrue(dropped)

    def test_every_op_kind_passes_when_valid(self):
        ops = [{'op': 'set_light', 'level': 'brighter'}, {'op': 'set_material', 'target': 'floor', 'value': 'floor_wood'},
               {'op': 'set_color', 'target': 'wall', 'value': 'sage_green'}, {'op': 'set_seats', 'delta': 4},
               {'op': 'add', 'type': 'plant', 'count': 2, 'near': 'window'}, {'op': 'remove', 'target': 'table_2_3'},
               {'op': 'move', 'target': 'table_2_3', 'dx': 0.3, 'dy': 0}, {'op': 'resize', 'target': 'table_2_3', 'scale': 1.2},
               {'op': 'set_style', 'mods': ['cozier']}, {'op': 'set_style', 'value': 'modern'},
               {'op': 'replace', 'target': 'table_2_3', 'with': 'table_2_oak_w'}]
        kept, dropped, _ = B.split_ops(ops, self.cand)
        self.assertEqual(dropped, [])
        self.assertEqual([k['op'] for k in kept], [o['op'] for o in ops])

    def test_furniture_material_becomes_model_replace(self):
        kept, dropped, notes = B.split_ops([{'op': 'set_material', 'target': 'table_2_3', 'value': 'wood'}], self.cand)
        self.assertEqual(kept, [{'op': 'replace', 'target': 'table_2_3', 'with': 'table_2_wood_i'}])
        self.assertTrue(notes)

    def test_missing_model_resolved_or_explained(self):
        kept, _, _ = B.split_ops([{'op': 'replace', 'target': 'sofa_0', 'with': 'sofa_leather_w'}], self.cand)
        self.assertEqual(kept[0]['with'], 'sofa_leather_i')
        kept, dropped, _ = B.split_ops([{'op': 'replace', 'target': 'table_2_3', 'with': 'table_glass_w'}], self.cand)
        self.assertEqual(kept, [])
        self.assertIn('고를 수 있는 재질', dropped[0]['message'])

    def test_light_level_in_mods_becomes_set_light(self):
        kept, dropped, _ = B.split_ops([{'op': 'set_style', 'value': 'vintage_industrial'},
                                        {'op': 'set_style', 'mods': ['warmer']}], self.cand)
        self.assertEqual(kept, [{'op': 'set_style', 'value': 'vintage_industrial'}, {'op': 'set_light', 'level': 'warmer'}])
        self.assertEqual(dropped, [])

    def test_extra_field_removed_with_notice_and_bad_one_dropped_only(self):
        kept, dropped, notes = B.split_ops([{'op': 'resize', 'target': 'table_2_3', 'scale': 1.2, 'shape': 'square'},
                                            {'op': 'move', 'target': 'nope_9', 'dx': 0.3, 'dy': 0}], self.cand)
        self.assertEqual(kept, [{'op': 'resize', 'target': 'table_2_3', 'scale': 1.2}])
        self.assertIn('shape', notes[0])
        self.assertEqual(len(dropped), 1)
