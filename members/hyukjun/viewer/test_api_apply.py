"""로컬 시제품 API의 A.X 출력 전달·저장 분기 검사. HTTP·모델 서버는 호출하지 않음."""
import copy
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

import serve
import c1_view
import layout

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / 'yappang/ax/client'))
from ax_client import AXClient


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.state = json.loads(pathlib.Path('D:/cafe-preset/assets/c1view/state/T2_a.json').read_text(encoding='utf-8'))
        serve.AX_HISTORY.clear()

    def test_spoken_warmth_keeps_visible_vintage_style(self):
        answer = {'final': {'intent': 'modify', 'ops': [
            {'op': 'set_style', 'value': 'white_minimal', 'mods': ['cozier']}]},
            'history': [], 'ms': 123}
        with patch.object(serve, '_state', return_value=(None, self.state)), \
             patch.object(AXClient, 'ask', return_value=answer) as ask, \
             patch.object(serve, 'api_apply', return_value={'changed': True}) as apply:
            serve.api_chat({'scene': 'T2_a', 'style': 'vintage_industrial', 'text': '따뜻한 분위기로 만들어줘'})
            self.assertIn('style=vintage_industrial', ask.call_args.args[0])
            self.assertEqual(ask.call_args.args[2], '따뜻한 분위기로 만들어줘')
            ops = apply.call_args.args[0]['ax_output']['ops']
            self.assertEqual(ops[0], {'op': 'set_style', 'value': 'vintage_industrial'})
            self.assertEqual(ops[1], {'op': 'set_style', 'mods': ['cozier']})

    def test_apply_saves_actual_changed_space(self):
        with patch.object(serve, '_state', return_value=(None, self.state)), patch.object(c1_view, 'save') as save:
            result = serve.api_apply({'scene': 'T2_a', 'ax_output': {'intent': 'modify', 'ops': [
                {'op': 'set_material', 'target': 'floor', 'value': 'floor_wood'}]}})
            self.assertTrue(result['changed'])
            self.assertEqual(save.call_args.args[2]['surfaces']['floor'], 'floor_wood')
            self.assertEqual(save.call_args.args[2]['surfaces']['floor_source'], 'user')

    def test_clarify_does_not_save(self):
        with patch.object(serve, '_state', return_value=(None, self.state)), patch.object(c1_view, 'save') as save:
            result = serve.api_apply({'scene': 'T2_a', 'ax_output': {'intent': 'clarify',
                'target': None, 'field': 'target', 'question': '어떤 가구인가요?', 'options': []}})
            self.assertFalse(result['changed'])
            save.assert_not_called()

    def test_infeasible_requirements_does_not_save_scenes(self):
        state = json.loads(pathlib.Path('D:/cafe-preset/assets/c1view/state/T1_a.json').read_text(encoding='utf-8'))
        with patch.object(serve, '_state', return_value=(None, state)), patch.object(c1_view, 'save') as save:
            with self.assertRaises(layout.LayoutInfeasible):
                serve.api_apply({'scene': 'T1_a', 'ax_output': {'intent': 'requirements',
                    'style': 'recommend', 'purpose': {}}})
            save.assert_not_called()

    def test_unknown_asset_is_blocked_before_save(self):
        with patch.object(serve, '_state', return_value=(None, self.state)), patch.object(c1_view, 'save') as save:
            with self.assertRaises(ValueError):
                serve.api_apply({'scene': 'T2_a', 'ax_output': {'intent': 'modify', 'ops': [
                    {'op': 'replace', 'target': 'table_2_3', 'with': 'not_downloaded_model'}]}})
            save.assert_not_called()

    def test_table_cannot_become_sofa_by_wrong_model_id(self):
        with patch.object(serve, '_state', return_value=(None, self.state)), patch.object(c1_view, 'save') as save:
            with self.assertRaises(ValueError):
                serve.api_apply({'scene': 'T2_a', 'ax_output': {'intent': 'modify', 'ops': [
                    {'op': 'replace', 'target': 'table_2_3', 'with': 'sofa_leather_m'}]}})
            save.assert_not_called()

    def test_actual_client_response_is_applied_and_history_retained(self):
        answer = {'final': {'intent': 'modify', 'ops': [{'op': 'set_light', 'level': 'brighter'}]},
                  'history': [{'role': 'user', 'content': '밝게 해 줘'}], 'ms': 123}
        with patch.object(serve, '_state', side_effect=lambda *a: (None, copy.deepcopy(self.state))), \
             patch.object(c1_view, 'save'), patch.object(AXClient, 'ask', return_value=answer) as ask:
            result = serve.api_chat({'scene': 'T2_a', 'selected': 'table_2_3', 'text': '밝게 해 줘'})
            self.assertTrue(result['changed'])
            self.assertEqual(result['ax_ms'], 123)
            self.assertEqual(serve.AX_HISTORY['T2_a'], answer['history'])
            self.assertIn('선택한 물체: table_2_3', ask.call_args.args[0])

    def test_disconnected_model_cannot_fake_success(self):
        with patch.object(serve, '_state', return_value=(None, self.state)), \
             patch.object(c1_view, 'save') as save, patch.object(AXClient, 'ask', side_effect=OSError('offline')):
            with self.assertRaises(ConnectionError):
                serve.api_chat({'scene': 'T2_a', 'text': '밝게 해 줘'})
            save.assert_not_called()


if __name__ == '__main__':
    unittest.main()
